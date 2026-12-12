"""Corrections to known errors in QUL Tafsir exports.

A few QUL files group ayahs inconsistently: a passage claims an ayah that
also starts or points to another passage, and the import refuses the file.
Each correction in ``data/qul_corrections.json`` is tied to the SHA-256 of
the exact file it was written for, so it never touches another version, and
it checks the file still looks as expected before changing anything. The
QUL files themselves are not edited.

Supported operations:

``set_ayah_keys``
    Replace a passage's declared ayah list (``before`` -> ``after``).
``move_group``
    A passage is filed under the wrong first ayah. Move it from ``group``
    to ``to``, make ``to``'s ayah list ``ayah_keys`` (its other ayahs point
    to ``to``), and point ``group`` to ``point_to``.
``blank_text``
    A passage holds a placeholder instead of commentary. If its readable
    text is exactly ``before``, make it blank, like a passage where the
    author wrote nothing.
"""

import copy
from pathlib import Path

CORRECTIONS = Path(__file__).parent / 'data' / 'qul_corrections.json'


def _fail(fix, message):
    raise ValueError(f"Correction for {fix.get('group')} no longer matches the file: {message}")


def _set_ayah_keys(tafsir, fix):
    row = tafsir.get(fix['group'])
    if not isinstance(row, dict) or row.get('ayah_keys') != fix['before']:
        _fail(fix, f"expected ayah_keys {fix['before']}")
    row['ayah_keys'] = list(fix['after'])


def _move_group(tafsir, fix):
    old, new, keys = fix['group'], fix['to'], fix['ayah_keys']
    row = tafsir.get(old)
    if not isinstance(row, dict) or row.get('ayah_keys') != fix['before']:
        _fail(fix, f"expected {old} to be a passage covering {fix['before']}")
    if keys[0] != new or any(tafsir.get(key) != old for key in keys):
        _fail(fix, f"expected {', '.join(keys)} to point to {old}")
    target = tafsir.get(fix['point_to'])
    if not isinstance(target, dict) or old not in (target.get('ayah_keys') or [old]):
        _fail(fix, f"expected {fix['point_to']} to be a passage claiming {old}")
    tafsir[new] = {**row, 'ayah_keys': list(keys)}
    for key in keys[1:]:
        tafsir[key] = new
    tafsir[old] = fix['point_to']


def _blank_text(tafsir, fix):
    from .qul_import import readable_text

    row = tafsir.get(fix['group'])
    if not isinstance(row, dict) or readable_text(row.get('text', '')) != fix['before']:
        _fail(fix, f"expected the text {fix['before']!r}")
    row['text'] = ''


OPERATIONS = {'set_ayah_keys': _set_ayah_keys, 'move_group': _move_group, 'blank_text': _blank_text}


def apply_corrections(tafsir, sha256, corrections=None):
    """Return ``(tafsir, applied)``: a corrected copy of ``tafsir`` and one
    line per correction applied. Unchanged if none is recorded for ``sha256``."""
    from .qul_import import read_json

    known = read_json(corrections or CORRECTIONS)
    entry = known.get(sha256)
    if not entry:
        return tafsir, []
    fixed = copy.deepcopy(tafsir)
    applied = []
    for fix in entry['fixes']:
        operation = OPERATIONS.get(fix.get('op'))
        if operation is None:
            raise ValueError(f"Unknown correction: {fix.get('op')}")
        operation(fixed, fix)
        applied.append(f"{entry['file']} {fix['group']}: {fix['reason']}")
    return fixed, applied
