"""Persist a validated snapshot without changing already imported source content."""

"""Persists validated QUL corpus snapshots into the Django database.

Coordinates Quran and Tafsir ingestion while preserving existing source
content and relational integrity.
"""

from django.db import transaction

from apps.quran.models import Surah, Ayah
from apps.tafsir.models import TafsirSource, TafsirEntry, TafsirEntryAyah


@transaction.atomic
def persist_snapshot(snapshot, *, slug, name, author='', source_url=''):
    # Import is intended to run as a single administrative operation, not concurrently.
    existing_surahs = Surah.objects.in_bulk()
    new_surahs = []
    for key, row in snapshot.surahs.items():
        number = int(key)
        values = dict(name_arabic=row['name_arabic'], name_english=row['name_simple'], ayah_count=row['verses_count'])
        current = existing_surahs.get(number)
        if current is None:
            new_surahs.append(Surah(number=number, **values))
        elif current.ayah_count != values['ayah_count']:
            raise ValueError(f'Existing Surah {number} has a different verse count.')
    Surah.objects.bulk_create(new_surahs, batch_size=500)

    ayahs = {obj.verse_key: obj for obj in Ayah.objects.all()}
    new_ayahs = []
    for key, text in snapshot.verses.items():
        if key in ayahs:
            if ayahs[key].arabic_text != text:
                raise ValueError(f'Existing Quran text differs at {key}; refusing overwrite.')
        else:
            s, a = map(int, key.split(':'))
            new_ayahs.append(Ayah(surah_id=s, number=a, arabic_text=text))
    Ayah.objects.bulk_create(new_ayahs, batch_size=500)
    ayahs = {obj.verse_key: obj for obj in Ayah.objects.all()}

    source, _ = TafsirSource.objects.get_or_create(slug=slug, defaults={
        'name': name, 'author': author, 'language': 'ar', 'source_url': source_url,
        'metadata': {'provider': 'QUL', 'tafsir_sha256': snapshot.tafsir_sha256,
                     'corrections': list(snapshot.corrections),
                     'quran_sha256': snapshot.quran_sha256, 'quran_script': 'imlaei'},
    })
    if source.language != 'ar':
        raise ValueError(f'Existing source {slug} is not Arabic.')
    old_hash = source.metadata.get('tafsir_sha256')
    if old_hash and old_hash != snapshot.tafsir_sha256:
        raise ValueError(f'Source {slug} already has a different snapshot; use an explicit revision workflow.')
    old_entries = {e.group_key: e for e in source.entries.all()}
    incoming_keys = {p.group_key for p in snapshot.passages}
    if set(old_entries) - incoming_keys:
        raise ValueError('Existing source contains groups absent from the import.')
    new_entries = []
    for passage in snapshot.passages:
        entry = old_entries.get(passage.group_key)
        if entry is None:
            new_entries.append(TafsirEntry(source=source, group_key=passage.group_key,
                source_arabic=passage.text, metadata={'source_html': passage.html}))
        elif entry.source_arabic != passage.text or entry.metadata.get('source_html') != passage.html:
            raise ValueError(f'Existing Tafsir differs at {passage.group_key}; refusing overwrite.')
    TafsirEntry.objects.bulk_create(new_entries, batch_size=200)
    entries = {e.group_key: e for e in source.entries.all()}
    existing_links = {}
    for link in TafsirEntryAyah.objects.filter(entry__source=source).select_related('ayah'):
        existing_links.setdefault(link.entry_id, {})[link.position] = link.ayah.verse_key
    new_links = []
    for passage in snapshot.passages:
        entry = entries[passage.group_key]
        expected = dict(enumerate(passage.ayah_keys, 1))
        current = existing_links.get(entry.pk, {})
        if any(expected.get(pos) != key for pos, key in current.items()):
            raise ValueError(f'Existing Ayah mapping differs at {passage.group_key}.')
        for position, key in expected.items():
            if position not in current:
                new_links.append(TafsirEntryAyah(entry=entry, ayah=ayahs[key], position=position))
    TafsirEntryAyah.objects.bulk_create(new_links, batch_size=500)
    return {'surahs': len(new_surahs), 'ayahs': len(new_ayahs), 'entries': len(new_entries), 'links': len(new_links)}


def match_translation(snapshot, *, slug):
    """Pair translated passages with the Arabic entries of an imported source.

    Returns (matched, mismatched). matched is a list of (entry, passage).
    mismatched is a list of (passage, reason): the file groups those ayahs
    differently from the Arabic source, or the Arabic entry is already split
    into several segments, so one translation cannot cover it.
    """
    try:
        source = TafsirSource.objects.get(slug=slug)
    except TafsirSource.DoesNotExist:
        raise ValueError(f'Tafsir source {slug} is not imported. Import the Arabic Tafsir first.') from None
    if source.language != 'ar':
        raise ValueError(f'Source {slug} is not Arabic.')
    entries = {e.group_key: e for e in source.entries.prefetch_related('ayah_links__ayah', 'segments')}
    matched, mismatched = [], []
    for passage in snapshot.passages:
        entry = entries.get(passage.group_key)
        if entry is None or {link.ayah.verse_key for link in entry.ayah_links.all()} != set(passage.ayah_keys):
            mismatched.append((passage, MISMATCH_GROUPING))
            continue
        segments = list(entry.segments.all())
        if segments and not (len(segments) == 1 and segments[0].source_arabic == entry.source_arabic):
            mismatched.append((passage, MISMATCH_SEGMENTED))
            continue
        matched.append((entry, passage))
    return matched, mismatched


MISMATCH_GROUPING = 'grouped differently from the Arabic source'
MISMATCH_SEGMENTED = 'already split into several segments'


def describe_mismatches(mismatched, limit=10):
    lines = []
    for reason in (MISMATCH_GROUPING, MISMATCH_SEGMENTED):
        passages = [p for p, r in mismatched if r == reason]
        if not passages:
            continue
        shown = ', '.join(p.group_key if len(p.ayah_keys) == 1 else f'{p.ayah_keys[0]}-{p.ayah_keys[-1]}'
                          for p in passages[:limit])
        more = f' and {len(passages) - limit} more' if len(passages) > limit else ''
        lines.append(f'{len(passages)} {reason}: {shown}{more}.')
    return ' '.join(lines)


def find_conflicts(matched, language):
    """Group keys whose imported (version 1) text differs from this file."""
    from apps.reviews.models import TranslationRevision

    wanted = {entry.pk: passage for entry, passage in matched if passage.text}
    first = (TranslationRevision.objects
             .filter(version=1, translation__language=language, translation__segment__entry_id__in=wanted)
             .values_list('translation__segment__entry_id', 'text'))
    return sorted((wanted[pk].group_key for pk, text in first if text != wanted[pk].text),
                  key=lambda key: tuple(map(int, key.split(':'))))


@transaction.atomic
def persist_translation(snapshot, *, slug, language, skip_mismatched=False):
    """Register each matched passage as a pending translation of one segment
    covering the whole Arabic entry. Re-running is safe; changed text is refused."""
    from apps.reviews.models import Translation
    from apps.reviews.services import get_verification_service
    from apps.tafsir.services import SegmentInput, register_segments
    from verification.errors import ReviewError

    matched, mismatched = match_translation(snapshot, slug=slug)
    if mismatched and not skip_mismatched:
        raise ValueError(describe_mismatches(mismatched) + ' Use --skip-mismatched to import the rest.')
    service = get_verification_service()
    counts = {'segments': 0, 'translations': 0, 'unchanged': 0, 'blank': 0, 'skipped_mismatched': len(mismatched)}
    for entry, passage in matched:
        if not entry.source_arabic or not passage.text:
            # A blank passage has nothing to translate or review.
            counts['blank'] += 1
            continue
        # match_translation only lets through entries with no segments or one whole-entry segment.
        segment = next(iter(entry.segments.all()), None)
        if segment is None:
            try:
                segment = register_segments(tafsir_source=slug, group_key=entry.group_key,
                                            segments=[SegmentInput(entry.source_arabic, 'entry')])[0]
            except ReviewError as exc:
                raise ValueError(f'{entry.group_key}: {exc}') from exc
            counts['segments'] += 1
        existing = Translation.objects.filter(segment=segment, language=language).first()
        if existing is not None:
            first = existing.revisions.get(version=1)
            if first.text != passage.text:
                raise ValueError(f'{entry.group_key}: a different {language} translation is already imported; '
                                 'changes go through review, not re-import.')
            counts['unchanged'] += 1
            continue
        try:
            service.register({
                'segment_id': segment.segment_id,
                'source_arabic': segment.source_arabic,
                'language': language,
                'translation': passage.text,
                'tafsir_source': slug,
                'group_key': entry.group_key,
                'source_html': passage.html,
                'import': {'provider': 'QUL', 'file_sha256': snapshot.sha256},
            }, language)
        except ReviewError as exc:
            raise ValueError(f'{entry.group_key}: {exc}') from exc
        counts['translations'] += 1
    return counts
