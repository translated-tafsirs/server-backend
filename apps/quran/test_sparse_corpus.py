"""Test explicit sparse import and round trips of all four incomplete corpora."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from django.test import TestCase, SimpleTestCase
from apps.quran.qul_import import load_snapshot
from apps.quran.services import persist_snapshot
from apps.tafsir.models import TafsirSource, TafsirEntryAyah
from apps.tafsir.translation_integration import prepare_entries
from verification.errors import NotFound

ROOT = Path(__file__).resolve().parents[2] / 'data'
QURAN = ROOT / 'imlaei-script-ayah-by-ayah.json'

class SparseParsingTests(SimpleTestCase):
    def test_strict_and_opt_in(self):
        with TemporaryDirectory() as t:
            path = Path(t)/'sample.json'
            path.write_text(json.dumps({'1:1': {'text':'<div class=ar lang=ar></div>', 'ayah_keys':['1:1','1:2']}, '1:2':'1:1', '1:3':{'text':'شرح'}}))
            with self.assertRaises(ValueError): load_snapshot(QURAN,path,'sample')
            snap = load_snapshot(QURAN,path,'sample',allow_sparse=True)
            self.assertEqual(snap.unavailable, (('1:1', ('1:1','1:2')),))
            self.assertEqual([p.group_key for p in snap.passages], ['1:3'])

    def test_malformed_not_silently_skipped(self):
        with TemporaryDirectory() as t:
            path = Path(t)/'sample.json'
            for row in ({'text':None}, {'text':'<script>bad</script>'}, {'text':42}, {'text':'<p></p>'}):
                path.write_text(json.dumps({'1:1':row}))
                with self.subTest(row=row), self.assertRaises(ValueError):
                    load_snapshot(QURAN,path,'sample',allow_sparse=True)

@skipUnless(os.environ.get('RUN_CORPUS_TESTS') == '1', 'Set RUN_CORPUS_TESTS=1')
class SparseCorpusTests(TestCase):
    def test_all_sparse_sources(self):
        for slug,n,links,missing in [('tafsir-ibn-abi-hatim',2211,2211,168),('tafsir-ibn-abi-zamanin',5178,5178,776),('tafsir-ibn-al-qayyim',1387,2064,4172),('tafsir-ibn-uthaymeen',1667,3457,2780)]:
            with self.subTest(slug=slug):
                snap=load_snapshot(QURAN,ROOT/f'{slug}.json',slug,allow_sparse=True)
                self.assertEqual(len(snap.passages),n)
                self.assertEqual(len(snap.unavailable),missing)
                self.assertEqual(persist_snapshot(snap,slug=slug,name=slug)['entries'],n)
                src=TafsirSource.objects.get(slug=slug)
                self.assertEqual(src.metadata['unavailable_groups'],{k:list(v) for k,v in snap.unavailable})
                self.assertEqual(dict(src.entries.values_list('group_key','source_arabic')),{p.group_key:p.text for p in snap.passages})
                actual={}
                for group,s,a in TafsirEntryAyah.objects.filter(entry__source=src).order_by('entry__group_key','position').values_list('entry__group_key','ayah__surah_id','ayah__number'):
                    actual.setdefault(group,[]).append(f'{s}:{a}')
                self.assertEqual(actual,{p.group_key:list(p.ayah_keys) for p in snap.passages})
                self.assertEqual(sum(map(len,actual.values())),links)
                self.assertEqual(persist_snapshot(snap,slug=slug,name=slug)['entries'],0)
                key=snap.unavailable[0][0]
                with self.assertRaises(NotFound): prepare_entries(source=slug,split=lambda s:[s],chunk_chars=200000,group_keys=[key])

class AvailabilityAPITests(TestCase):
    def test_availability_distinguishes_states(self):
        from apps.quran.models import Surah, Ayah
        from apps.tafsir.models import TafsirEntry
        surah=Surah.objects.create(number=1,name_arabic='الفاتحة',name_english='Al-Fatihah',ayah_count=7)
        a1,a2,a3=[Ayah.objects.create(surah=surah,number=n,arabic_text='نص') for n in (1,2,3)]
        src=TafsirSource.objects.create(slug='sample',name='Sample',metadata={'unavailable_groups':{'1:2':['1:2']}})
        entry=TafsirEntry.objects.create(source=src,group_key='1:1',source_arabic='شرح')
        TafsirEntryAyah.objects.create(entry=entry,ayah=a1,position=1)
        for n,expected in [(1,'available'),(2,'source_unavailable'),(3,'not_in_imported_corpus')]:
            response=self.client.get(f'/api/v1/tafsir/availability/sample/1/{n}')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['status'],expected)
        self.assertEqual(self.client.get('/api/v1/tafsir/availability/nonexistent/1/1').status_code,404)
