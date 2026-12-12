"""Tests the corrections to known errors in QUL Tafsir exports."""

import json
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from apps.quran.corrections import CORRECTIONS, apply_corrections
from apps.quran.qul_import import file_hash, read_json, validate_tafsir_groups


def keys(surah, first, last):
    return [f'{surah}:{n}' for n in range(first, last + 1)]


class CorrectionTests(SimpleTestCase):
    def setUp(self):
        self.path = Path(self.enterContext(__import__('tempfile').TemporaryDirectory())) / 'fixes.json'

    def write(self, fixes):
        self.path.write_text(json.dumps({'abc': {'file': 'test.json', 'fixes': fixes}}))
        return self.path

    def test_unknown_file_is_unchanged(self):
        tafsir = {'1:1': {'text': 'x'}}
        fixed, applied = apply_corrections(tafsir, 'other', self.write([]))
        self.assertIs(fixed, tafsir)
        self.assertEqual(applied, [])

    def test_set_ayah_keys(self):
        tafsir = {'1:1': {'text': 'a', 'ayah_keys': keys(1, 1, 3)}, '1:2': '1:1', '1:3': {'text': 'b'}}
        fixed, applied = apply_corrections(tafsir, 'abc', self.write([{
            'op': 'set_ayah_keys', 'group': '1:1', 'before': keys(1, 1, 3), 'after': keys(1, 1, 2), 'reason': 'r'}]))
        self.assertEqual(fixed['1:1']['ayah_keys'], keys(1, 1, 2))
        self.assertEqual(tafsir['1:1']['ayah_keys'], keys(1, 1, 3))  # the input is not modified
        self.assertEqual(applied, ['test.json 1:1: r'])
        validate_tafsir_groups(fixed, set(keys(1, 1, 3)))

    def test_move_group(self):
        tafsir = {'1:1': {'text': 'a', 'ayah_keys': keys(1, 1, 2)},
                  '1:2': {'text': 'b', 'ayah_keys': keys(1, 2, 4)}, '1:3': '1:2', '1:4': '1:2'}
        fixed, _ = apply_corrections(tafsir, 'abc', self.write([{
            'op': 'move_group', 'group': '1:2', 'to': '1:3', 'before': keys(1, 2, 4),
            'ayah_keys': keys(1, 3, 4), 'point_to': '1:1', 'reason': 'r'}]))
        self.assertEqual(fixed, {'1:1': {'text': 'a', 'ayah_keys': keys(1, 1, 2)}, '1:2': '1:1',
                                 '1:3': {'text': 'b', 'ayah_keys': keys(1, 3, 4)}, '1:4': '1:3'})
        validate_tafsir_groups(fixed, set(keys(1, 1, 4)))

    def test_blank_text(self):
        tafsir = {'1:1': {'text': '<div class=ar lang=ar><p>3470</p></div>'}}
        fixed, _ = apply_corrections(tafsir, 'abc', self.write([{
            'op': 'blank_text', 'group': '1:1', 'before': '3470', 'reason': 'r'}]))
        self.assertEqual(fixed['1:1']['text'], '')
        tafsir['1:1']['text'] = '<p>Real commentary</p>'
        with self.assertRaisesMessage(ValueError, "expected the text '3470'"):
            apply_corrections(tafsir, 'abc', self.write([{
                'op': 'blank_text', 'group': '1:1', 'before': '3470', 'reason': 'r'}]))

    def test_changed_file_is_refused(self):
        tafsir = {'1:1': {'text': 'a', 'ayah_keys': keys(1, 1, 2)}, '1:2': '1:1'}
        with self.assertRaisesMessage(ValueError, 'no longer matches the file'):
            apply_corrections(tafsir, 'abc', self.write([{
                'op': 'set_ayah_keys', 'group': '1:1', 'before': keys(1, 1, 3), 'after': keys(1, 1, 2), 'reason': 'r'}]))

    def test_unknown_operation(self):
        with self.assertRaisesMessage(ValueError, 'Unknown correction'):
            apply_corrections({}, 'abc', self.write([{'op': 'delete', 'group': '1:1', 'reason': 'r'}]))


class ShippedCorrectionTests(SimpleTestCase):
    """The recorded corrections fix the QUL files in tafsirs/."""

    def test_recorded_files_validate_after_correction(self):
        expected = {f'{s}:{a}' for s, row in read_json(Path(settings.BASE_DIR) / 'apps/quran/data/surahs.json').items()
                    for a in range(1, row['verses_count'] + 1)}
        for sha, entry in read_json(CORRECTIONS).items():
            if sha.startswith('_'):
                continue
            path = Path(settings.BASE_DIR) / 'tafsirs' / entry['file']
            if not path.exists() or file_hash(path) != sha:
                continue
            with self.subTest(entry['file']):
                tafsir = read_json(path)
                with self.assertRaisesMessage(ValueError, 'Inconsistent group membership'):
                    validate_tafsir_groups(tafsir, expected)
                fixed, applied = apply_corrections(tafsir, sha)
                self.assertEqual(len(applied), len(entry['fixes']))
                validate_tafsir_groups(fixed, expected)
