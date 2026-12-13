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
    'alquran_cloud': (PROVIDER, PROVIDER_URL),
}


def passage(surah, from_ayah, to_ayah):
    """The reader's passage player: one file per ayah with its word timings (QUL
    export when installed, else the CDN with none), and a credit per source used."""
    ayahs = []
    for ayah in range(from_ayah, to_ayah + 1):
        key = f'{surah}:{ayah}'
        row = recitation_data(key)
        if row['audio_url']:
            ayahs.append({'verse_key': key, 'url': row['audio_url'],
                          'segments': row['audio_segments'], 'source': row['audio_source']})
    used = []
    for a in ayahs:
        if a['source'] not in used:
            used.append(a['source'])
    return {
        'reciter': RECITER,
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
