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
import os
import tempfile

from qul_tafsir import load_qul_quran_script, parse_ayah_key, format_ayah_key
from qul_tafsir import AyahCollection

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
    corrections: tuple[str, ...] = ()


def validate_tafsir_groups(tafsir, expected):
    """Check the QUL object/pointer tafsir format; return (groups, pointers)."""
    if not tafsir or not set(tafsir) <= expected:
        raise ValueError('Tafsir is empty or contains unknown verse keys.')
    groups = {key: row for key, row in tafsir.items() if isinstance(row, dict)}
    pointers = defaultdict(set)
    for key, row in tafsir.items():
        if isinstance(row, str):
            if row not in groups:
                raise ValueError(f'Dangling or non-group pointer: {key} -> {row}')
            pointers[row].add(key)
        elif not isinstance(row, dict):
            raise ValueError(f'Invalid Tafsir record: {key}')
    for key, row in groups.items():
        members = {key} | pointers[key]
        if 'ayah_keys' in row:
            declared = row['ayah_keys']
            if not isinstance(declared, list) or len(declared) != len(set(declared)) or set(declared) != members:
                raise ValueError(f'Inconsistent group membership: {key}')
        # Blank is normal: the author wrote nothing on those ayahs. QUL writes
        # it as empty markup or as {} with no text at all.
        if not isinstance(row.get('text', ''), str):
            raise ValueError(f'Invalid Tafsir text: {key}')
    return groups, pointers


def load_snapshot(quran_path, tafsir_path, source, surahs_path=DEFAULT_SURAHS):
    quran = read_json(quran_path)
    from .corrections import apply_corrections

    tafsir_sha256 = file_hash(tafsir_path)
    tafsir, corrections = apply_corrections(read_json(tafsir_path), tafsir_sha256)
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
    groups, pointers = validate_tafsir_groups(tafsir, expected)
    collection = load_qul_quran_script(quran_path)
    if corrections:
        # The parser reads a file: give it the corrected copy.
        with tempfile.NamedTemporaryFile('w', suffix='.json', encoding='utf-8', delete=False) as f:
            json.dump(tafsir, f, ensure_ascii=False)
        try:
            collection.add_tafsir_from_qul_json(f.name, source)
        finally:
            os.unlink(f.name)
    else:
        collection.add_tafsir_from_qul_json(tafsir_path, source)
    verses = {ayah.key: ayah.text for ayah in collection}
    if verses != {key: row['text'] for key, row in quran.items()}:
        raise ValueError('Parsed Quran differs from supplied text.')
    passages = []
    seen = set()
    for entry in collection.unique_tafsir_entries(source):
        if entry.group_key not in groups or set(entry.ayah_keys) != ({entry.group_key} | pointers[entry.group_key]):
            raise ValueError(f'Unexpected parser group: {entry.group_key}')
        if seen.intersection(entry.ayah_keys):
            raise ValueError(f'Overlapping Tafsir groups: {entry.group_key}')
        seen.update(entry.ayah_keys)
        text = readable_text(entry.text)
        passages.append(Passage(entry.group_key, entry.ayah_keys, text, entry.text))
    if seen != set(tafsir) or len(passages) != len(groups):
        raise ValueError('Parsed Tafsir coverage differs from supplied data.')
    return Snapshot(surahs, verses, tuple(passages), file_hash(quran_path), tafsir_sha256, tuple(corrections))


@dataclass(frozen=True)
class TranslationSnapshot:
    passages: tuple[Passage, ...]
    sha256: str
    corrections: tuple[str, ...] = ()


def ayah_order(key):
    return parse_ayah_key(key)


def load_translation(tafsir_path, expected):
    """Read a translated tafsir in the same QUL format as the Arabic files.

    `expected` is the set of ayah keys the translation may refer to.
    """
    from .corrections import apply_corrections

    sha256 = file_hash(tafsir_path)
    tafsir, corrections = apply_corrections(read_json(tafsir_path), sha256)
    groups, pointers = validate_tafsir_groups(tafsir, expected)
    passages = []
    for key in sorted(groups, key=ayah_order):
        html = groups[key].get('text', '')
        text = readable_text(html)
        keys = tuple(sorted({key} | pointers[key], key=ayah_order))
        passages.append(Passage(key, keys, text, html))
    return TranslationSnapshot(tuple(passages), sha256, tuple(corrections))
