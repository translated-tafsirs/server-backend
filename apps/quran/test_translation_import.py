"""Tests importing a translated Tafsir in the QUL format with
`import_qul --language`."""

import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.quran.qul_import import Passage, Snapshot
from apps.quran.services import persist_snapshot
from apps.reviews.models import Translation, TranslationRevision
from apps.tafsir.models import TafsirEntry, TafsirSegment


ENGLISH = {
    '1:1': {'text': '<p>On the first two ayahs.</p>', 'ayah_keys': ['1:1', '1:2']},
    '1:2': '1:1',
    '1:3': {'text': '<div><p>On the third</p><p>ayah.</p></div>'},
}


class TranslationImportTests(TestCase):
    def setUp(self):
        persist_snapshot(Snapshot(
            {'1': {'id': 1, 'name_arabic': 'Test', 'name_simple': 'Test', 'verses_count': 3}},
            {'1:1': 'Ayah one', '1:2': 'Ayah two', '1:3': 'Ayah three'},
            (Passage('1:1', ('1:1', '1:2'), 'Arabic one and two', '<p>Arabic one and two</p>'),
             Passage('1:3', ('1:3',), 'Arabic three', '<p>Arabic three</p>')),
            'quran-hash', 'tafsir-hash',
        ), slug='test-tafsir', name='Test Tafsir')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, data, name='en.json'):
        path = Path(self.tmp.name) / name
        path.write_text(json.dumps(data), encoding='utf-8')
        return str(path)

    def run_import(self, data=ENGLISH, *args, language='en', source='test-tafsir'):
        out, err = StringIO(), StringIO()
        call_command('import_qul', '--tafsir', self.write(data), '--source', source,
                     '--language', language, *args, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def test_dry_run_writes_nothing(self):
        out, _ = self.run_import(ENGLISH, '--dry-run')
        self.assertIn('2 en passages, 2 match test-tafsir, 0 do not', out)
        self.assertFalse(TafsirSegment.objects.exists())
        self.assertFalse(Translation.objects.exists())

    def test_import_creates_pending_translations(self):
        out, _ = self.run_import()
        self.assertIn("'segments': 2, 'translations': 2", out)
        entry = TafsirEntry.objects.get(group_key='1:3')
        segment = entry.segments.get()
        self.assertEqual(segment.segment_id, 'test-tafsir:1:3:seg-001')
        self.assertEqual(segment.source_arabic, 'Arabic three')
        revision = TranslationRevision.objects.get(translation__segment=segment)
        self.assertEqual((revision.version, revision.author, revision.status), (1, None, 'pending'))
        self.assertEqual(revision.text, 'On the third\nayah.')
        self.assertEqual(revision.translation.language, 'en')
        self.assertEqual(revision.qa_report['source_html'], ENGLISH['1:3']['text'])
        self.assertEqual(revision.qa_report['group_key'], '1:3')

        # imported translations start hidden from readers until a maintainer releases them
        url = f'/api/v1/translations/by-entry/{entry.pk}'
        self.assertEqual(self.client.get(url, {'language': 'en'}).json()['items'], [])
        from apps.reviews.models import TranslationRelease
        TranslationRelease.objects.create(source=entry.source, language='en', released=True)
        page = self.client.get(url, {'language': 'en'}).json()
        self.assertEqual([item['text'] for item in page['items']], ['On the third\nayah.'])

    def test_imported_translations_reach_the_review_queue(self):
        from django.contrib.auth import get_user_model
        from apps.accounts.models import ReviewerStatus
        from apps.accounts.services import apply_for_reviewer

        self.run_import()
        reviewer = get_user_model().objects.create_user(username='queue_reviewer')
        profile = apply_for_reviewer(reviewer, ['en'])
        profile.status = ReviewerStatus.APPROVED
        profile.save()
        self.client.force_login(reviewer)
        page = self.client.get('/api/v1/reviews/pending', {'language': 'en'}).json()
        self.assertEqual(len(page['items']), 2)

    def test_rerun_is_unchanged(self):
        self.run_import()
        out, _ = self.run_import()
        self.assertIn("'segments': 0, 'translations': 0, 'unchanged': 2", out)
        self.assertEqual(TranslationRevision.objects.count(), 2)

    def test_changed_text_is_refused(self):
        self.run_import()
        changed = {**ENGLISH, '1:3': {'text': '<p>Different</p>'}}
        with self.assertRaisesMessage(CommandError, '1 groups already have a different en translation: 1:3.'):
            self.run_import(changed, '--dry-run')
        with self.assertRaisesMessage(CommandError, 'already have a different en translation'):
            self.run_import(changed)
        self.assertEqual(TranslationRevision.objects.get(translation__segment__entry__group_key='1:3').text,
                         'On the third\nayah.')

    def test_second_language_reuses_segments(self):
        self.run_import()
        self.run_import({'1:1': {'text': 'Hausa'}, '1:2': '1:1', '1:3': {'text': 'Hausa 3'}}, language='ha')
        self.assertEqual(TafsirSegment.objects.count(), 2)
        self.assertEqual(Translation.objects.filter(language='ha').count(), 2)

    def test_mismatched_grouping_stops_the_import(self):
        regrouped = {'1:1': {'text': 'One'}, '1:2': {'text': 'Two'}, '1:3': {'text': 'Three'}}
        with self.assertRaisesMessage(CommandError, '2 grouped differently from the Arabic source: 1:1, 1:2.'):
            self.run_import(regrouped)
        self.assertFalse(Translation.objects.exists())

    def test_skip_mismatched_imports_the_rest(self):
        regrouped = {'1:1': {'text': 'One'}, '1:2': {'text': 'Two'}, '1:3': {'text': 'Three'}}
        out, err = self.run_import(regrouped, '--skip-mismatched')
        self.assertIn('They will be skipped', err)
        self.assertIn("'translations': 1", out)
        self.assertEqual(list(Translation.objects.values_list('segment__entry__group_key', flat=True)), ['1:3'])

    def test_entry_split_into_several_segments_is_a_mismatch(self):
        from apps.tafsir.services import SegmentInput, register_segments
        register_segments(tafsir_source='test-tafsir', group_key='1:3',
                          segments=[SegmentInput('Arabic'), SegmentInput('three')])
        with self.assertRaisesMessage(CommandError, '1 already split into several segments: 1:3.'):
            self.run_import(ENGLISH, '--dry-run')
        out, _ = self.run_import(ENGLISH, '--skip-mismatched')
        self.assertIn("'translations': 1", out)
        self.assertFalse(Translation.objects.filter(segment__entry__group_key='1:3').exists())

    def test_existing_whole_entry_segment_is_reused(self):
        from apps.tafsir.services import SegmentInput, register_segments
        register_segments(tafsir_source='test-tafsir', group_key='1:3', segments=[SegmentInput('Arabic three')])
        out, _ = self.run_import()
        self.assertIn("'segments': 1, 'translations': 2", out)
        self.assertEqual(TafsirSegment.objects.get(entry__group_key='1:3').segment_kind, 'prose')

    def test_blank_translation_is_skipped(self):
        out, _ = self.run_import({**ENGLISH, '1:3': {'text': '<div></div>'}})
        self.assertIn("'translations': 1, 'unchanged': 0, 'blank': 1", out)
        self.assertFalse(TafsirSegment.objects.filter(entry__group_key='1:3').exists())

    def test_blank_file_passage_is_not_a_conflict(self):
        self.run_import()
        out, _ = self.run_import({**ENGLISH, '1:3': {}})
        self.assertIn("'unchanged': 1, 'blank': 1", out)

    def test_blank_arabic_passage_gets_no_translation(self):
        persist_snapshot(Snapshot(
            {'1': {'id': 1, 'name_arabic': 'Test', 'name_simple': 'Test', 'verses_count': 3}},
            {'1:1': 'Ayah one', '1:2': 'Ayah two', '1:3': 'Ayah three'},
            (Passage('1:1', ('1:1', '1:2'), '', '<div></div>'),
             Passage('1:3', ('1:3',), 'Arabic three', '<p>Arabic three</p>')),
            'quran-hash', 'blank-hash',
        ), slug='blank-tafsir', name='Blank Tafsir')
        out, _ = self.run_import(source='blank-tafsir')
        self.assertIn("'translations': 1, 'unchanged': 0, 'blank': 1", out)
        self.assertEqual(list(Translation.objects.values_list('segment__entry__group_key', flat=True)), ['1:3'])

    def test_unknown_ayah_is_refused(self):
        with self.assertRaises(CommandError):
            self.run_import({'2:1': {'text': 'Not imported'}})

    def test_source_must_be_imported(self):
        with self.assertRaisesMessage(CommandError, 'Import the Arabic Tafsir first'):
            self.run_import(source='missing')

    def test_invalid_language(self):
        with self.assertRaises(CommandError):
            self.run_import(language='english!')

    def test_inactive_language_warns(self):
        _, err = self.run_import(language='fr')
        self.assertIn('fr is not an active language', err)
        self.assertEqual(Translation.objects.filter(language='fr').count(), 2)

    def test_arabic_import_still_needs_quran_and_name(self):
        with self.assertRaisesMessage(CommandError, '--quran and --name are required'):
            call_command('import_qul', '--tafsir', self.write(ENGLISH), '--source', 'other')
