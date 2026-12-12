"""Tests QUL dataset parsing, text extraction, corpus ingestion and
preservation of canonical source content.
"""

from dataclasses import replace
from django.test import TestCase, SimpleTestCase
from apps.quran.models import Surah, Ayah
from apps.tafsir.models import TafsirEntry, TafsirEntryAyah
from apps.quran.qul_import import Snapshot, Passage, readable_text, validate_tafsir_groups
from apps.quran.services import persist_snapshot


class TextExtractionTests(SimpleTestCase):
    def test_markup(self):
        self.assertEqual(readable_text('<p>first <span>quote</span></p><p>second</p>'), 'first quote\nsecond')


class BlankPassageTests(SimpleTestCase):
    def test_blank_passage_is_valid(self):
        groups, _ = validate_tafsir_groups({'1:1': {'text': '<div class=ar lang=ar></div>'}, '1:2': '1:1'}, {'1:1', '1:2'})
        self.assertEqual(readable_text(groups['1:1']['text']), '')

    def test_passage_without_text_is_blank(self):
        validate_tafsir_groups({'1:1': {}}, {'1:1'})

    def test_text_must_still_be_a_string(self):
        with self.assertRaisesMessage(ValueError, 'Invalid Tafsir text: 1:1'):
            validate_tafsir_groups({'1:1': {'text': 5}}, {'1:1'})


class IngestionTests(TestCase):
    def setUp(self):
        self.snapshot = Snapshot(
            {'1': {'id': 1, 'name_arabic': 'Test', 'name_simple': 'Test', 'verses_count': 2}},
            {'1:1': 'Test one', '1:2': 'Test two'},
            (Passage('1:1', ('1:1', '1:2'), 'Test passage', '<p>Test passage</p>'),),
            'test-quran-hash', 'test-tafsir-hash',
        )

    def persist(self, snapshot=None):
        return persist_snapshot(snapshot or self.snapshot, slug='test-tafsir', name='Test Tafsir')

    def test_import_and_repeat(self):
        self.assertEqual(self.persist(), {'surahs': 1, 'ayahs': 2, 'entries': 1, 'links': 2})
        entry = TafsirEntry.objects.get()
        self.assertEqual(entry.metadata['source_html'], '<p>Test passage</p>')
        self.assertEqual([link.ayah.verse_key for link in entry.ayah_links.all()], ['1:1', '1:2'])
        self.assertEqual(self.persist(), {'surahs': 0, 'ayahs': 0, 'entries': 0, 'links': 0})
        self.assertEqual(TafsirEntry.objects.get().pk, entry.pk)
        self.assertEqual(TafsirEntryAyah.objects.count(), 2)

    def test_blank_passage_is_stored_empty(self):
        blank = replace(self.snapshot, passages=(Passage('1:1', ('1:1', '1:2'), '', '<div></div>'),))
        self.assertEqual(self.persist(blank)['entries'], 1)
        entry = TafsirEntry.objects.get()
        self.assertEqual(entry.source_arabic, '')
        self.assertEqual(entry.ayah_links.count(), 2)
        self.assertEqual(self.persist(blank)['entries'], 0)

    def test_conflicting_text_is_rejected(self):
        self.persist()
        changed = replace(self.snapshot, verses={'1:1': 'Changed', '1:2': 'Test two'})
        with self.assertRaises(ValueError):
            self.persist(changed)
        self.assertEqual(Ayah.objects.get(surah_id=1, number=1).arabic_text, 'Test one')

    def test_transaction_rolls_back(self):
        self.persist()
        invalid = replace(self.snapshot, surahs={**self.snapshot.surahs, '2': {'id': 2, 'name_arabic': 'Test', 'name_simple': 'Test', 'verses_count': 1}}, verses={'1:1': 'Changed', '1:2': 'Test two', '2:1': 'Test three'})
        with self.assertRaises(ValueError):
            self.persist(invalid)
        self.assertFalse(Surah.objects.filter(pk=2).exists())


class BundledTafsirFileTests(SimpleTestCase):
    """Every Tafsir file in tafsirs/ has consistent ayah groups."""

    def test_groups_are_consistent(self):
        from pathlib import Path
        from django.conf import settings
        from apps.quran.qul_import import DEFAULT_SURAHS, read_json

        surahs = read_json(DEFAULT_SURAHS)
        expected = {f'{s}:{a}' for s, row in surahs.items() for a in range(1, row['verses_count'] + 1)}
        for path in sorted((Path(settings.BASE_DIR) / 'tafsirs').glob('*.json')):
            with self.subTest(path.name):
                validate_tafsir_groups(read_json(path), expected)
