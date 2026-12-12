"""Tests QUL dataset parsing, text extraction, corpus ingestion and
preservation of canonical source content.
"""

from dataclasses import replace
from django.test import TestCase, SimpleTestCase
from apps.quran.models import Surah, Ayah
from apps.tafsir.models import TafsirEntry, TafsirEntryAyah
from apps.quran.qul_import import Snapshot, Passage, readable_text
from apps.quran.services import persist_snapshot


class TextExtractionTests(SimpleTestCase):
    def test_markup(self):
        self.assertEqual(readable_text('<p>first <span>quote</span></p><p>second</p>'), 'first quote\nsecond')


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

    def test_overlapping_ayah_memberships_persist(self):
        snapshot = replace(self.snapshot, passages=(
            Passage('1:1', ('1:1', '1:2'), 'First passage', '<p>First passage</p>'),
            Passage('1:2', ('1:2',), 'Second passage', '<p>Second passage</p>'),
        ))
        self.persist(snapshot)
        self.assertEqual(TafsirEntry.objects.filter(ayahs__number=2).count(), 2)
        self.assertEqual(TafsirEntryAyah.objects.count(), 3)
        self.assertEqual(self.persist(snapshot)['links'], 0)
