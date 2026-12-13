"""Provide matching QUL audio and word timings, with audio-only CDN fallback.

The fallback uses canonical 1–6236 numbering, not database primary keys.
"""

import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

RECITATION_BASE = 'https://cdn.islamic.network/quran/audio/128/ar.alafasy'
RECITER = 'Mishary Rashid Alafasy'
PROVIDER = 'Al Quran Cloud'
PROVIDER_URL = 'https://alquran.cloud/cdn'


def _load_ranges():
    data = json.loads((Path(__file__).parent / 'data' / 'surahs.json').read_text(encoding='utf-8'))
    ranges = {}
    offset = 0
    for surah in range(1, 115):
        count = data[str(surah)]['verses_count']
        ranges[surah] = (offset, count)
        offset += count
    if offset != 6236:
        raise ValueError('Unexpected Quran verse count in surah metadata.')
    return ranges


_RANGES = _load_ranges()


def ayah_count(surah: int) -> int | None:
    """How many ayahs a surah has (from the bundled metadata), or None."""
    entry = _RANGES.get(surah)
    return entry[1] if entry else None


def recitation_url(verse_key: str) -> str | None:
    """Return a streaming URL, or None for an invalid canonical ayah key."""
    try:
        surah, ayah = map(int, verse_key.split(':'))
        offset, count = _RANGES[surah]
    except (AttributeError, ValueError, KeyError):
        return None
    if not 1 <= ayah <= count or verse_key != f'{surah}:{ayah}':
        return None
    return f'{RECITATION_BASE}/{offset + ayah}.mp3'


# QUL's ayah-by-ayah JSON is keyed by surah:ayah. Its millisecond timing
# segments belong to the recording in the SAME row, never a different CDN.
logger = logging.getLogger(__name__)
DEFAULT_QUL_PATH = Path(__file__).parent / 'data' / 'alafasy_recitation.json'


def _segments(value):
    """Accept ordered, one-based word positions and valid millisecond ranges.

    Repeated word positions are permitted (a reciter may repeat a phrase).
    An incomplete or malformed set is discarded, not guessed or repaired.
    """
    if not isinstance(value, list) or not value:
        return []
    positions = set()
    last_start = -1
    for item in value:
        if (not isinstance(item, list) or len(item) != 3
                or any(type(n) is not int for n in item)):
            return []
        word, start, end = item
        if word < 1 or start < 0 or end <= start or start < last_start:
            return []
        last_start = start
        positions.add(word)
    if min(positions) != 1 or max(positions) != len(positions):
        return []
    return value


def load_qul(path):
    """Read a QUL ayah-by-ayah JSON export; reject unsafe or invalid rows."""
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('Expected QUL JSON object keyed by surah:ayah.')
    records = {}
    for key, row in data.items():
        if not recitation_url(key) or not isinstance(row, dict):
            continue
        surah, ayah = map(int, key.split(':'))
        if (row.get('surah_number', surah) != surah
                or row.get('ayah_number', ayah) != ayah):
            continue
        url = row.get('audio_url')
        if not isinstance(url, str) or any(c.isspace() for c in url):
            continue
        try:
            parsed = urlsplit(url)
            if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
                continue
        except ValueError:
            continue
        records[key] = {'audio_url': url, 'audio_segments': _segments(row.get('segments')),
                        'audio_source': 'qul'}
    return records


@lru_cache(maxsize=1)
def qul_index():
    """Load once per process. Restart Django after replacing the export."""
    path = Path(os.environ.get('QUL_RECITATION_JSON') or DEFAULT_QUL_PATH)
    try:
        return load_qul(path)
    except (OSError, ValueError) as exc:
        logger.warning('QUL recitation data unavailable (%s); using audio-only fallback.', exc)
        return {}


SOURCES = {
    'qul': ('QUL', 'https://qul.tarteel.ai/resources/recitation/mishari-rashid-al-afasy-ayah-by-ayah'),
    'quran_foundation': ('Quran Foundation', 'https://quran.foundation'),
    'alquran_cloud': (PROVIDER, PROVIDER_URL),
}


# ---- Quran Foundation: ayah-by-ayah audio with word timings ----
# GET /recitations/{id}/by_chapter/{surah}?fields=segments gives each ayah's file and the
# timings of its words. The timings belong to that file, so the two are always served together
# (never QF timings with the CDN's copy). Cached per surah; on any failure the player falls back
# to the CDN without timings. `python manage.py check_recitation <surah>` shows what QF returns.

def _qf_url(url):
    """QF gives file paths relative to its audio host, or protocol-relative URLs."""
    from django.conf import settings
    if not isinstance(url, str) or not url or any(c.isspace() for c in url):
        return None
    if url.startswith('//'):
        url = 'https:' + url
    elif not url.startswith(('https://', 'http://')):
        url = settings.QF_AUDIO_BASE + url.lstrip('/')
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        return None
    return url


def qf_segments(value):
    """QF word timings as [word, start ms, end ms], word counted from 1. QF has sent both
    [word, start, end] and [index, word, start, end]; positions counted from 0 are shifted.
    Anything that doesn't validate (see _segments) gives none, never a guess."""
    if not isinstance(value, list) or not value:
        return []
    rows = []
    for item in value:
        if not isinstance(item, list) or any(type(n) is not int for n in item):
            return []
        if len(item) == 3:
            rows.append(list(item))
        elif len(item) == 4:
            rows.append([item[1], item[2], item[3]])
        else:
            return []
    if rows and min(r[0] for r in rows) == 0:
        rows = [[r[0] + 1, r[1], r[2]] for r in rows]
    return _segments(rows)


DEFAULT_RECITER = {'id': None, 'name': RECITER, 'style': 'Murattal'}


def qf_reciters():
    """Quran Foundation's recitations, [{id, name, style}], cached; [] when unavailable."""
    from django.conf import settings
    from django.core.cache import cache
    from apps.content import client

    if not client.is_configured():
        return []
    cached = cache.get('qf:reciters')
    if cached is not None:
        return cached
    try:
        data = client.get('/resources/recitations')
    except client.ContentAPIError as exc:
        logger.warning('Quran Foundation reciters unavailable (%s).', exc)
        cache.set('qf:reciters', [], 300)
        return []
    out = []
    for r in data.get('recitations') or []:
        rid = r.get('id')
        name = (r.get('translated_name') or {}).get('name') or r.get('reciter_name')
        if type(rid) is int and isinstance(name, str) and name.strip():
            style = r.get('style') if isinstance(r.get('style'), str) else ''
            out.append({'id': rid, 'name': name.strip(), 'style': style or ''})
    cache.set('qf:reciters', out, settings.QF_CACHE_SECONDS)
    return out


def reciters():
    """The reciters the player offers: QF's list, or just the default (Alafasy) without QF.
    The default's id is QF_RECITATION_ID."""
    from django.conf import settings
    found = qf_reciters()
    if not found:
        return [dict(DEFAULT_RECITER, id=settings.QF_RECITATION_ID)]
    return found


def qf_chapter(surah, recitation_id=None):
    """{verse_key: {audio_url, audio_segments, audio_source}} for one surah of one QF
    recitation. Cached; {} when QF isn't configured, refuses or gives nothing usable."""
    from django.conf import settings
    from django.core.cache import cache
    from apps.content import client

    if not client.is_configured():
        return {}
    recitation_id = recitation_id or settings.QF_RECITATION_ID
    key = f'qf:recitation:{recitation_id}:{surah}'
    rows = cache.get(key)
    if rows is not None:
        return rows
    rows, page = {}, 1
    try:
        while page:
            data = client.get(f'/recitations/{recitation_id}/by_chapter/{surah}',
                              {'fields': 'segments', 'per_page': 50, 'page': page})
            for f in data.get('audio_files') or []:
                verse_key, url = f.get('verse_key'), _qf_url(f.get('url'))
                if url and recitation_url(verse_key or ''):
                    rows[verse_key] = {'audio_url': url, 'audio_segments': qf_segments(f.get('segments')),
                                       'audio_source': 'quran_foundation'}
            page = (data.get('pagination') or {}).get('next_page')
    except client.ContentAPIError as exc:
        logger.warning('Quran Foundation recitation unavailable for surah %s (%s); using the CDN.', surah, exc)
        cache.set(key, {}, 300)   # try again in 5 minutes
        return {}
    cache.set(key, rows, settings.QF_CACHE_SECONDS)
    return rows


def passage(surah, from_ayah, to_ayah, reciter=None):
    """The reader's passage player: one file per ayah with its word timings, and a credit
    per source used. Order: QUL's export when installed, then Quran Foundation (audio with
    word timings), then the Al Quran Cloud CDN (audio only)."""
    from django.conf import settings
    default = settings.QF_RECITATION_ID
    reciter = reciter or default
    chosen = next((r for r in reciters() if r['id'] == reciter), None)
    if reciter != default and chosen:
        # another reciter: Quran Foundation only (QUL's file and the CDN are Alafasy)
        qf = qf_chapter(surah, reciter)
        rows = [(f'{surah}:{a}', qf.get(f'{surah}:{a}')) for a in range(from_ayah, to_ayah + 1)]
        if all(row for _, row in rows):
            ayahs = [{'verse_key': k, 'url': r['audio_url'], 'segments': r['audio_segments'], 'source': r['audio_source']}
                     for k, r in rows]
            return {'reciter': chosen['name'], 'reciter_id': reciter, 'fallback': False,
                    'credits': [{'name': SOURCES['quran_foundation'][0], 'url': SOURCES['quran_foundation'][1]}],
                    'ayahs': ayahs}
        # not available now: play the default reciter, and say so
        result = passage(surah, from_ayah, to_ayah)
        result['fallback'] = True
        return result
    ayahs, qf = [], None
    for ayah in range(from_ayah, to_ayah + 1):
        key = f'{surah}:{ayah}'
        row = qul_index().get(key)
        if row is None:
            qf = qf_chapter(surah) if qf is None else qf
            row = qf.get(key) or recitation_data(key)
        if row['audio_url']:
            ayahs.append({'verse_key': key, 'url': row['audio_url'],
                          'segments': row['audio_segments'], 'source': row['audio_source']})
    used = []
    for a in ayahs:
        if a['source'] not in used:
            used.append(a['source'])
    return {
        'reciter': RECITER, 'reciter_id': default, 'fallback': False,
        'credits': [{'name': SOURCES[s][0], 'url': SOURCES[s][1]} for s in used if s in SOURCES],
        'ayahs': ayahs,
    }


def recitation_data(verse_key):
    """Keep the source URL and its timings together; fallback is audio only."""
    row = qul_index().get(verse_key)
    if row is not None:
        return row
    url = recitation_url(verse_key)
    return {'audio_url': url, 'audio_segments': [],
            'audio_source': 'alquran_cloud' if url else None}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Validate an Alafasy QUL JSON export.')
    parser.add_argument('path', nargs='?', default=DEFAULT_QUL_PATH)
    args = parser.parse_args()
    try:
        rows = load_qul(args.path)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'Cannot read QUL export: {exc}\n')
    timed = sum(bool(row['audio_segments']) for row in rows.values())
    print(f'Valid audio URLs: {len(rows)}/6236; structurally valid timing sets: {timed}/6236')
    if timed != 6236:
        print('Incomplete dataset; untimed or missing ayahs will play without word highlighting.')
        raise SystemExit(1)
