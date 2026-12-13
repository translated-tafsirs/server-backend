"""Resolve canonical ayah keys to recorded Alafasy audio on Al Quran Cloud.

The CDN uses a global 1–6236 ayah number, not the database primary key.
Use the bundled complete surah metadata so partial database imports are safe.
"""

import json
from pathlib import Path

RECITATION_BASE = 'https://cdn.islamic.network/quran/audio/128/ar.alafasy'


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
