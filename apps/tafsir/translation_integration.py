"""Bridge canonical Django Tafsir entries to translation results and persist
initial revisions through VerificationService without altering review history.

The database snapshot is read synchronously; no transaction spans LLM calls.
"""
from dataclasses import dataclass
from typing import Callable
import unicodedata

from django.db import transaction

from apps.reviews.models import Translation
from apps.reviews.services import get_verification_service
from verification.contracts import require_text, TranslationInput
from verification.errors import Conflict, InvalidInput, NotFound
from verification.languages import normalize_language

from .models import TafsirEntry, TafsirSource
from .services import SegmentInput, build_segment_id, register_segments, validate_segmentation


@dataclass(frozen=True)
class PreparedSegment:
    segment_id: str
    text: str
    kind: str


@dataclass(frozen=True)
class PreparedEntry:
    source: str
    group_key: str
    arabic: str
    ayahs: tuple[tuple[str, str], ...]
    segments: tuple[PreparedSegment, ...]


@dataclass(frozen=True)
class PipelineResult:
    source: str
    language: str
    echo: bool
    reports: tuple[dict, ...]


def _ayahs(entry):
    return tuple((link.ayah.verse_key, link.ayah.arabic_text)
                 for link in entry.ayah_links.select_related('ayah').order_by('position'))


def prepare_entries(*, source: str, split: Callable[[str], list[str]],
                    chunk_chars: int, group_keys=None, limit=None):
    """Plan source-aligned chunks without writes. Reuse any registered segments."""
    if limit is not None and limit < 1:
        raise InvalidInput('Limit must be positive.')
    if chunk_chars < 1:
        raise InvalidInput('Chunk budget must be positive.')
    if not TafsirSource.objects.filter(slug=source, language='ar').exists():
        raise NotFound(f'Arabic Tafsir source not found: {source}')
    query = TafsirEntry.objects.filter(source__slug=source).select_related('source')
    if group_keys:
        query = query.filter(group_key__in=group_keys)
    keys = list(query.values_list('group_key', flat=True))
    if group_keys and set(group_keys) != set(keys):
        raise NotFound(f'Unknown groups: {sorted(set(group_keys) - set(keys))}')
    keys.sort(key=lambda key: tuple(map(int, key.split(':'))))
    if limit is not None:
        keys = keys[:limit]
    if not keys:
        raise NotFound('No Tafsir entries selected.')
    entries = {e.group_key: e for e in query.filter(group_key__in=keys).prefetch_related('segments')}
    prepared = []
    for key in keys:
        entry = entries[key]
        ayahs = _ayahs(entry)
        if not ayahs or key not in {k for k, _ in ayahs}:
            raise InvalidInput(f'Missing or invalid Ayah mapping for {key}.')
        existing = sorted(entry.segments.all(), key=lambda s: s.segment_order)
        if existing:
            segments = tuple(PreparedSegment(s.segment_id, s.source_arabic, s.segment_kind)
                             for s in existing)
            if any(s.segment_order != i or not s.segment_id.strip()
                   for i, s in enumerate(existing, 1)):
                raise Conflict(f'Invalid existing segment identities at {key}.')
        else:
            segments = tuple(PreparedSegment(build_segment_id(entry, i), text, 'prose')
                             for i, text in enumerate(split(entry.source_arabic), 1))
        try:
            validate_segmentation(entry.source_arabic, [SegmentInput(s.text, s.kind) for s in segments])
        except InvalidInput as exc:
            if existing:
                raise Conflict(f'Existing segments at {key} do not cover canonical Arabic: {exc}. '
                               'Inspect the stored segments; no automatic replacement.') from exc
            raise
        if any(len(s.text) > chunk_chars for s in segments):
            raise InvalidInput(f'Segment at {key} exceeds chunk_chars={chunk_chars}; '
                               'raise the budget or inspect chunking. Existing boundaries cannot change.')
        prepared.append(PreparedEntry(source, key, entry.source_arabic, ayahs, segments))
    return tuple(prepared)


# Hard safety gate for clear source echo, prompt leakage and wrong-script output.
# This is not language identification: English and Turkish share a script;
# Arabic and Urdu do too. Legitimate mixed-script quotations are allowed.
_PROMPT_MARKERS = (
    '<tafsir>', '</tafsir>', '<arabic_source>', '</arabic_source>',
    '<current_translation>', '</current_translation>', '<translation>', '</translation>',
    '<problems>', '</problems>', '<verses>', '</verses>',
    '# translation instructions', '# source reference', '# target reference',
)
_TARGET_SCRIPTS = {'en': 'LATIN', 'tr': 'LATIN', 'hi': 'DEVANAGARI', 'ur': 'ARABIC'}


def validate_target_text(source, translation, language, sid):
    if any(marker in translation.casefold() for marker in _PROMPT_MARKERS):
        raise InvalidInput(f'Prompt leakage detected: {sid}.')
    primary = language.split('-')[0]
    from .language_gate import normalized_echo
    if primary != 'ar' and normalized_echo(source) == normalized_echo(translation):
        raise InvalidInput(f'Untranslated source echo: {sid}.')
    script = _TARGET_SCRIPTS.get(primary)
    letters = [c for c in translation if c.isalpha()]
    if any(c.isalpha() for c in source) and not letters:
        raise InvalidInput(f'No letters in translation of text: {sid}.')
    if script and letters and not any(script in unicodedata.name(c, '') for c in letters):
        raise InvalidInput(f'No expected {script} letters in translation: {sid}.')


@transaction.atomic
def persist_results(entries, result: PipelineResult, *, allow_open_major=False):
    """Validate all results and commit one batch atomically; never overwrite v1."""
    if result.echo is not False:
        raise InvalidInput('Echo/dry-run results cannot be persisted.')
    language = normalize_language(result.language)
    if not entries or any(e.source != result.source for e in entries):
        raise InvalidInput('Pipeline source does not match the prepared entries.')
    expected = {s.segment_id: (e, s) for e in entries for s in e.segments}
    if len(expected) != sum(len(e.segments) for e in entries):
        raise InvalidInput('Duplicate prepared segment IDs.')
    reports = {}
    for report in result.reports:
        if not isinstance(report, dict):
            raise InvalidInput('Invalid pipeline report.')
        sid = require_text(report.get('segment_id'), 'Segment ID')
        if sid not in expected or sid in reports:
            raise InvalidInput(f'Unexpected or duplicate pipeline result: {sid}')
        entry, segment = expected[sid]
        if (report.get('source_arabic') != segment.text
                or report.get('tafsir_source') != entry.source
                or report.get('group_key') != entry.group_key
                or report.get('language') != language):
            raise InvalidInput(f'Pipeline result identity mismatch: {sid}')
        # Validate the complete contract even for a rerun of existing v1.
        # Existing translations must not bypass malformed payload validation.
        require_text(report.get('translation'), 'Translation')
        parsed = TranslationInput.from_report(report, language)
        if report.get('ayah_keys') != [key for key, _ in entry.ayahs]:
            raise InvalidInput(f'Pipeline Ayah mapping mismatch: {sid}')
        findings = report.get('open_problems')
        if (not isinstance(findings, list) or any(
                not isinstance(p, dict) or p.get('severity') not in ('minor', 'major')
                or not isinstance(p.get('explanation', ''), str) for p in findings)):
            raise InvalidInput(f'Invalid pipeline findings: {sid}')
        if any('prompt text' in p.get('explanation', '').casefold()
               and 'leaked' in p.get('explanation', '').casefold() for p in findings):
            raise InvalidInput(f'Prompt leakage detected: {sid}. No translations imported.')
        validate_target_text(segment.text, parsed.text, language, sid)
        if not allow_open_major and any(p.get('severity') == 'major' for p in findings):
            raise InvalidInput(f'Unresolved major finding at {sid}. Inspect pipeline artifacts before importing.')
        reports[sid] = report
    if set(reports) != set(expected):
        raise InvalidInput('Pipeline results do not cover all prepared segments.')

    service = get_verification_service()
    counts = {'created': 0, 'existing': 0, 'different_existing': 0}
    # Acquire entry locks in deterministic order to avoid cross-job deadlocks.
    for item in sorted(entries, key=lambda e: e.group_key):
        try:
            entry = TafsirEntry.objects.select_for_update().get(
                source__slug=item.source, group_key=item.group_key)
        except TafsirEntry.DoesNotExist as exc:
            raise Conflict('Canonical Tafsir entry disappeared during translation.') from exc
        if entry.source_arabic != item.arabic or _ayahs(entry) != item.ayahs:
            raise Conflict(f'Canonical source changed during translation: {item.group_key}')
        segments = register_segments(tafsir_source=item.source, group_key=item.group_key,
                                     segments=[SegmentInput(s.text, s.kind) for s in item.segments])
        for planned, segment in zip(item.segments, segments, strict=True):
            if segment.segment_id != planned.segment_id:
                raise Conflict('Segment identity changed during translation.')
            report = reports[planned.segment_id]
            current = Translation.objects.filter(segment=segment, language=language).first()
            if current is not None:
                initial = current.revisions.get(version=1)
                counts['existing'] += 1
                if initial.text != report['translation']:
                    counts['different_existing'] += 1
                continue
            service.register(report, language)
            counts['created'] += 1
    return counts
