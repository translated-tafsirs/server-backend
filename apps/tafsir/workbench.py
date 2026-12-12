"""Loopback-only operator GUI for selecting canonical passages and invoking the real command."""
import io
import logging
from pathlib import Path
from django.conf import settings
from django.core.management import call_command
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from apps.quran.models import Surah, Ayah
from apps.reviews.models import TranslationRevision
from .models import TafsirSource, TafsirEntry

log = logging.getLogger(__name__)
LANGUAGES = {'en': 'English', 'tr': 'Turkish', 'hi': 'Hindi (draft)', 'ur': 'Urdu (draft)'}
MAX_CHARS = 20000


@never_cache
@require_http_methods(['GET', 'POST'])
@csrf_protect
def workbench(request):
    if not getattr(settings, 'WORKBENCH_ENABLED', False) or request.META.get('REMOTE_ADDR') not in ('127.0.0.1', '::1'):
        return HttpResponseForbidden('Local development only.')
    # Force host validation even if middleware configuration changes.
    request.get_host()
    sources = list(TafsirSource.objects.filter(language='ar').order_by('name'))
    surahs = list(Surah.objects.all())
    profiles = {code: label for code, label in LANGUAGES.items()
                if (Path(settings.BASE_DIR) / 'translation_pipeline' / 'profiles' / f'{code}.yaml').is_file()}
    data = request.POST if request.method == 'POST' else request.GET
    source = data.get('source', sources[0].slug if sources else '')
    surah = data.get('surah', '112' if any(s.number == 112 for s in surahs) else str(surahs[0].number) if surahs else '')
    ayah = data.get('ayah', '1')
    language = data.get('language', 'en')
    ctx = dict(sources=sources, surahs=surahs, profiles=profiles, source=source,
               surah=surah, ayah=ayah, language=language, entries=[], revisions=[], max_chars=MAX_CHARS)
    selected = None
    if source in {s.slug for s in sources} and surah.isascii() and surah.isdigit() and ayah.isascii() and ayah.isdigit() and len(surah) <= 3 and len(ayah) <= 3 and language in profiles:
        selected = Ayah.objects.filter(surah_id=int(surah), number=int(ayah)).first()
    if selected:
        ctx['verse'] = selected
        entries = list(TafsirEntry.objects.filter(source__slug=source, ayahs=selected).distinct().order_by('group_key'))
        ctx['entries'] = entries
        metadata = next(s.metadata for s in sources if s.slug == source)
        ctx['unavailable_groups'] = [key for key, members in metadata.get('unavailable_groups', {}).items()
                                     if selected.verse_key in members]
        ctx['chars'] = sum(len(e.source_arabic) for e in entries)
        ctx['can_run'] = bool(entries) and ctx['chars'] <= MAX_CHARS
    else:
        ctx['error'] = 'Choose an imported source, a valid Ayah and an installed profile.'
    if request.method == 'POST':
        mode = data.get('mode')
        if not ctx.get('can_run') or mode not in ('dry', 'live') or (mode == 'live' and data.get('confirm_live') != 'yes'):
            ctx['error'] = 'Invalid run selection, passage too large, or live usage not confirmed.'
            status = 400
        else:
            out = io.StringIO()
            try:
                call_command('translate_tafsir', source=source, profile=language,
                             group_key=[e.group_key for e in entries], dry_run=mode == 'dry',
                             check_language=data.get('check_language') == 'yes', stdout=out, stderr=out, no_color=True)
                ctx['output'] = out.getvalue()
                ctx['success'] = 'Dry run complete (no translation generated).' if mode == 'dry' else 'Command completed; inspect stored revisions below.'
                status = 200
            except Exception as exc:
                # Do not render raw provider exceptions (they may contain request data or credentials).
                log.warning('Workbench translation failed: %s', type(exc).__name__)
                detail = str(exc).lower()
                if '429' in detail or 'ratelimit' in detail or 'quota' in detail:
                    ctx['error'] = 'Provider quota/rate limit reached. Retry after quota resets; no failed batch imported.'
                elif 'language gate' in detail or 'requirements-language' in detail:
                    ctx['error'] = 'Language screening blocked the batch or detector unavailable. Inspect the local command output/artifacts.'
                else:
                    ctx['error'] = 'Pipeline failed. Run the equivalent command in your terminal for details.'
                status = 422
    else:
        status = 200
    if ctx['entries']:
        ctx['revisions'] = list(TranslationRevision.objects.filter(
            translation__segment__entry__in=ctx['entries'], translation__language=language
        ).select_related('translation__segment').order_by('translation__segment__entry__group_key', 'translation__segment__segment_order', 'version'))
        ctx['groups'] = ' '.join('--group-key ' + e.group_key for e in ctx['entries'])
    return render(request, 'tafsir/workbench.html', ctx, status=status)
