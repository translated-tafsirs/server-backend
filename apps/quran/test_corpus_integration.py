"""Opt-in full dataset ingestion tests in Django's isolated test database.
Run with RUN_CORPUS_TESTS=1; the intentionally incomplete datasets are audited
separately until a missing-commentary policy is approved.
"""
import os
from unittest import skipUnless
from django.conf import settings
from django.test import TestCase
from apps.quran.models import Surah, Ayah
from apps.quran.qul_import import load_snapshot
from apps.quran.services import persist_snapshot
from apps.tafsir.models import TafsirEntry, TafsirEntryAyah, TafsirSource


@skipUnless(os.environ.get('RUN_CORPUS_TESTS') == '1', 'Set RUN_CORPUS_TESTS=1 for full corpus database integration')
class FullCorpusIntegrationTests(TestCase):
    def test_all_valid_sources_roundtrip_and_repeat(self):
        root = settings.BASE_DIR / 'data'
        for slug, entries, links in [('tafsir-al-baghawi', 2152, 6236),
                                     ('tafsir-al-tabari', 3636, 6236),
                                     ('tafsir-as-saadi', 1738, 6237),
                                     ('tafsir-ibn-kathir', 1911, 6236)]:
            with self.subTest(source=slug):
                snap = load_snapshot(root/'imlaei-script-ayah-by-ayah.json', root/f'{slug}.json', slug)
                self.assertEqual(len(snap.passages), entries)
                self.assertEqual(sum(len(p.ayah_keys) for p in snap.passages), links)
                self.assertEqual(persist_snapshot(snap, slug=slug, name=slug)['entries'], entries)
                self.assertEqual(Surah.objects.count(), 114)
                self.assertEqual(Ayah.objects.count(), 6236)
                src = TafsirSource.objects.get(slug=slug)
                actual = dict(src.entries.values_list('group_key', 'source_arabic'))
                self.assertEqual(actual, {p.group_key: p.text for p in snap.passages})
                # Compare every canonical mapping, not just the link count.
                actual_links = {}
                for group, surah, ayah in TafsirEntryAyah.objects.filter(entry__source=src).order_by('entry__group_key', 'position').values_list('entry__group_key','ayah__surah_id','ayah__number'):
                    actual_links.setdefault(group, []).append(f'{surah}:{ayah}')
                self.assertEqual(actual_links, {p.group_key: list(p.ayah_keys) for p in snap.passages})
                self.assertEqual(persist_snapshot(snap, slug=slug, name=slug), {'surahs': 0, 'ayahs': 0, 'entries': 0, 'links': 0})
        self.assertEqual(TafsirEntry.objects.count(), 9437)
        self.assertEqual(TafsirEntryAyah.objects.count(), 24945)
