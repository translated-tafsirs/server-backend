"""Tests Tafsir database models and the relational integrity of commentary
sources, entries and associated Quranic Ayahs.
"""

from django.test import TestCase
from django.db import IntegrityError, transaction

from apps.quran.models import Surah, Ayah
from .models import TafsirSource, TafsirEntry, TafsirEntryAyah

# Create your tests here.
class TafsirDatabaseTests(TestCase):

    def setUp(self):
        self.surah = Surah.objects.create(
            number=1,
            name_arabic="Test Surah",
            ayah_count=7,
        )

        self.ayah1 = Ayah.objects.create(
            surah=self.surah,
            number=1,
            arabic_text="Test text 1",
        )

        self.ayah2 = Ayah.objects.create(
            surah=self.surah,
            number=2,
            arabic_text="Test text 2",
        )

        self.source = TafsirSource.objects.create(
            slug="test-tafsir",
            name="Test Tafsir",
        )

        self.entry = TafsirEntry.objects.create(
            source=self.source,
            group_key="1:1-2",
            source_arabic="Test grouped Tafsir passage",
        )

    def test_verse_key(self):
        self.assertEqual(self.ayah1.verse_key, "1:1")

    def test_grouped_tafsir(self):
        TafsirEntryAyah.objects.create(
            entry=self.entry,
            ayah=self.ayah1,
            position=1,
        )

        TafsirEntryAyah.objects.create(
            entry=self.entry,
            ayah=self.ayah2,
            position=2,
        )

        self.assertEqual(self.entry.ayahs.count(), 2)

        self.assertEqual(
            self.ayah1.tafsir_entries.first(),
            self.entry,
        )

    def test_duplicate_ayah_prevented(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Ayah.objects.create(
                    surah=self.surah,
                    number=1,
                    arabic_text="Duplicate",
                )

    def test_duplicate_tafsir_prevented(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TafsirEntry.objects.create(
                    source=self.source,
                    group_key="1:1-2",
                    source_arabic="Duplicate",
                )