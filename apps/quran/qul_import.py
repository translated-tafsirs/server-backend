"""Validate QUL ayah-by-ayah and grouped tafsir snapshots before DB writes."""

"""Reads and parses Quran and Tafsir datasets obtained from Quranic
Universal Library (QUL).

Extracts source text, validates dataset structures and constructs an
intermediate corpus snapshot for database ingestion.
"""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path

from qul_tafsir import load_qul_quran_script, parse_ayah_key

DEFAULT_SURAHS = Path(__file__).parent / 'data' / 'surahs.json'


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'Duplicate JSON key: {key}')
            result[key] = value
        return result
    with Path(path).open(encoding='utf-8-sig') as f:
        data = json.load(f, object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError(f'Expected JSON object: {path}')
    return data


def file_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


class TextExtractor(HTMLParser):
    blocks = {'p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'br', 'li', 'blockquote', 'tr'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.hidden += 1
        if not self.hidden and tag in self.blocks:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in {'script', 'style'} and self.hidden:
            self.hidden -= 1
        if not self.hidden and tag in self.blocks:
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def readable_text(html):
    parser = TextExtractor()
    parser.feed(html)
    parser.close()
    return '\n'.join(line.strip() for line in ''.join(parser.parts).splitlines() if line.strip())


@dataclass(frozen=True)
class Passage:
    group_key: str
    ayah_keys: tuple[str, ...]
    text: str
    html: str


@dataclass(frozen=True)
class Snapshot:
    surahs: dict
    verses: dict
    passages: tuple[Passage, ...]
    quran_sha256: str
    tafsir_sha256: str
    unavailable: tuple[tuple[str, tuple[str, ...]], ...] = ()


def load_snapshot(quran_path, tafsir_path, source, surahs_path=DEFAULT_SURAHS, *, allow_sparse=False):
    quran = read_json(quran_path)
    tafsir = read_json(tafsir_path)
    surahs = read_json(surahs_path)
    if set(surahs) != {str(n) for n in range(1, 115)}:
        raise ValueError('Surah metadata must contain chapters 1–114.')
    expected = set()
    for key, row in surahs.items():
        if row['id'] != int(key) or not isinstance(row['verses_count'], int) or row['verses_count'] < 1:
            raise ValueError(f'Invalid surah metadata: {key}')
        if not row['name_arabic'].strip() or not row['name_simple'].strip():
            raise ValueError(f'Missing surah names: {key}')
        expected.update(f'{key}:{n}' for n in range(1, row['verses_count'] + 1))
    if len(expected) != 6236 or set(quran) != expected:
        raise ValueError('Quran keys do not match the complete 6,236-ayah chapter metadata.')
    for key, row in quran.items():
        s, a = parse_ayah_key(key)
        if (not isinstance(row, dict) or row.get('verse_key') != key or
            row.get('surah') != s or row.get('ayah') != a or
            not isinstance(row.get('text'), str) or not row['text'].strip()):
            raise ValueError(f'Invalid Quran record: {key}')
    if not tafsir or not set(tafsir) <= expected:
        raise ValueError('Tafsir is empty or contains unknown verse keys.')
    # Validate the specific QUL export format before the permissive original parser runs.
    groups = {key: row for key, row in tafsir.items() if isinstance(row, dict)}
    pointers = defaultdict(set)
    for key, row in tafsir.items():
        if isinstance(row, str):
            if row not in groups:
                raise ValueError(f'Dangling or non-group pointer: {key} -> {row}')
            pointers[row].add(key)
        elif not isinstance(row, dict):
            raise ValueError(f'Invalid Tafsir record: {key}')
    # A group can explicitly include an ayah that is itself another group
    # anchor (e.g. As-Saadi 38:48 and 38:49). Its object occupies the JSON
    # key, so there cannot also be a string pointer at that key.
    # Keep both passages and all declared memberships, without using the
    # single-entry-per-ayah AyahCollection representation for Tafsir.
    passages = []
    unavailable = []
    seen = set()
    for key in sorted(groups, key=parse_ayah_key):
        row = groups[key]
        members = {key} | pointers[key]
        if 'ayah_keys' in row:
            declared = row['ayah_keys']
            if (not isinstance(declared, list)
                    or any(not isinstance(k, str) for k in declared)
                    or len(declared) != len(set(declared))
                    or not members <= set(declared)
                    or not (set(declared) - members) <= groups.keys()):
                raise ValueError(f'Inconsistent group membership: {key}')
            members = set(declared)
        html = row.get('text')
        # Only the exact placeholder shapes observed in the bundled QUL data.
        # Do not reinterpret arbitrary unreadable HTML or invalid text as absence.
        placeholder = (not row or (set(row) <= {'text', 'ayah_keys'}
                       and html == '<div class=ar lang=ar></div>'))
        if allow_sparse and placeholder:
            unavailable.append((key, tuple(sorted(members, key=parse_ayah_key))))
            seen.update(members)
            continue
        if not isinstance(html, str) or not html.strip():
            raise ValueError(f'Missing Tafsir text: {key}')
        text = readable_text(html)
        if not text:
            raise ValueError(f'Empty readable Tafsir: {key}')
        passages.append(Passage(key, tuple(sorted(members, key=parse_ayah_key)), text, html))
        seen.update(members)
    if seen != set(tafsir):
        raise ValueError('Parsed Tafsir coverage differs from supplied data.')
    collection = load_qul_quran_script(quran_path)
    verses = {ayah.key: ayah.text for ayah in collection}
    if verses != {key: row['text'] for key, row in quran.items()}:
        raise ValueError('Parsed Quran differs from supplied text.')
    return Snapshot(surahs, verses, tuple(passages), file_hash(quran_path), file_hash(tafsir_path), tuple(unavailable))
