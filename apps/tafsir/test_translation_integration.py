"""Tests canonical preparation and atomic import independently of external LLMs."""
from dataclasses import replace
from django.test import TestCase
from apps.quran.models import Ayah, Surah
from apps.reviews.models import Translation, TranslationRevision
from apps.reviews.publication import get_public_translation
from apps.tafsir.models import TafsirEntry, TafsirEntryAyah, TafsirSegment, TafsirSource
from apps.tafsir.services import SegmentInput, register_segments
from apps.tafsir.translation_integration import PipelineResult, prepare_entries, persist_results
from verification.errors import Conflict, InvalidInput


class TranslationIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        source = TafsirSource.objects.create(slug='sample', name='Sample')
        surah = Surah.objects.create(number=1, name_arabic='الفاتحة', ayah_count=7)
        ayah = Ayah.objects.create(surah=surah, number=1, arabic_text='بسم الله')
        cls.entry = TafsirEntry.objects.create(source=source, group_key='1:1', source_arabic='النص الأول. النص الثاني.')
        TafsirEntryAyah.objects.create(entry=cls.entry, ayah=ayah, position=1)

    def prepare(self):
        return prepare_entries(source='sample', split=lambda _: ['النص الأول.', 'النص الثاني.'], chunk_chars=100)

    def result(self, entries, language='en'):
        return PipelineResult('sample', language, False, tuple({
            'segment_id': s.segment_id, 'source_arabic': s.text, 'tafsir_source': e.source,
            'group_key': e.group_key, 'ayah_keys': [key for key, _ in e.ayahs], 'language': language, 'translation': f'Text {i} ({language}).',
            'open_problems': [{'severity': 'minor'}], 'uncertainties': [],
        } for e in entries for i, s in enumerate(e.segments)))

    def test_initial_pending_and_public_unverified(self):
        entries = self.prepare()
        self.assertEqual(TafsirSegment.objects.count(), 0)
        result = self.result(entries)
        self.assertEqual(persist_results(entries, result)['created'], 2)
        self.assertEqual(TranslationRevision.objects.count(), 2)
        row = TranslationRevision.objects.first()
        self.assertIsNone(row.author_id)
        self.assertEqual(row.status, 'pending')
        self.assertEqual(row.qa_report['open_problems'], [{'severity': 'minor'}])
        self.assertEqual(get_public_translation(row.translation_id)['verification_status'], 'unverified')

    def test_rerun_preserves_existing_and_adds_language(self):
        entries = self.prepare()
        result = self.result(entries)
        persist_results(entries, result)
        before = list(TranslationRevision.objects.values_list('pk', 'text', 'status', 'qa_report'))
        changed = replace(result, reports=tuple({**r, 'translation': 'Changed'} for r in result.reports))
        counts = persist_results(self.prepare(), changed)
        self.assertEqual(counts, {'created': 0, 'existing': 2, 'different_existing': 2})
        self.assertEqual(before, list(TranslationRevision.objects.values_list('pk', 'text', 'status', 'qa_report')))
        self.assertEqual(persist_results(self.prepare(), self.result(entries, 'tr'))['created'], 2)
        self.assertEqual(TafsirSegment.objects.count(), 2)
        self.assertEqual(Translation.objects.count(), 4)

    def test_registered_segmentation_reused_without_chunker(self):
        register_segments(tafsir_source='sample', group_key='1:1', segments=[SegmentInput(self.entry.source_arabic, 'prose')])
        entries = prepare_entries(source='sample', split=lambda _: self.fail('Must not rechunk'), chunk_chars=100)
        self.assertEqual(len(entries[0].segments), 1)
        self.assertEqual(entries[0].segments[0].text, self.entry.source_arabic)

    def test_echo_and_incomplete_results_rejected(self):
        entries = self.prepare()
        result = self.result(entries)
        for bad in [replace(result, echo=True), replace(result, reports=result.reports[:1]),
                    replace(result, reports=tuple({**r, 'source_arabic': 'changed'} for r in result.reports)),
                    replace(result, reports=tuple({**r, 'translation': ''} for r in result.reports))]:
            with self.assertRaises(InvalidInput):
                persist_results(entries, bad)
        self.assertEqual(TafsirSegment.objects.count(), 0)
        self.assertEqual(Translation.objects.count(), 0)

    def test_stale_source_and_conflicting_segmentation_rejected(self):
        entries = self.prepare()
        result = self.result(entries)
        TafsirEntry.objects.filter(pk=self.entry.pk).update(source_arabic='changed')
        with self.assertRaises(Conflict):
            persist_results(entries, result)
        TafsirEntry.objects.filter(pk=self.entry.pk).update(source_arabic=self.entry.source_arabic)
        register_segments(tafsir_source='sample', group_key='1:1', segments=[SegmentInput(self.entry.source_arabic)])
        with self.assertRaises(Conflict):
            persist_results(entries, result)
        self.assertEqual(Translation.objects.count(), 0)

    def test_partial_persistence_rolls_back_on_second_report(self):
        entries = self.prepare()
        result = self.result(entries)
        bad = replace(result, reports=(result.reports[0], {**result.reports[1], 'extra': object()}))
        with self.assertRaises(InvalidInput):
            persist_results(entries, bad)
        self.assertEqual(TafsirSegment.objects.count(), 0)
        self.assertEqual(Translation.objects.count(), 0)

    def test_major_findings_require_explicit_override(self):
        entries = self.prepare()
        result = self.result(entries)
        major = replace(result, reports=tuple({**r, 'open_problems': [{'severity': 'major', 'explanation': 'Potential omission'}]} for r in result.reports))
        with self.assertRaises(InvalidInput):
            persist_results(entries, major)
        self.assertEqual(Translation.objects.count(), 0)
        leak = replace(result, reports=tuple({**r, 'open_problems': [{'severity': 'major', 'explanation': 'Prompt text leaked into translation'}]} for r in result.reports))
        with self.assertRaises(InvalidInput):
            persist_results(entries, leak, allow_open_major=True)
        self.assertEqual(Translation.objects.count(), 0)
        self.assertEqual(persist_results(entries, major, allow_open_major=True)['created'], 2)

    def test_approved_revision_preserved_on_rerun(self):
        from django.contrib.auth import get_user_model
        from apps.reviews.services import get_verification_service
        from apps.reviews.repository import user_identity
        entries = self.prepare()
        result = self.result(entries)
        persist_results(entries, result)
        sid = entries[0].segments[0].segment_id
        author = get_user_model().objects.create_user(username='reviewer')
        maintainer = get_user_model().objects.create_user(username='maintainer')
        service = get_verification_service()
        service.amend(sid, 'en', 1, 'Corrected text.', user_identity(author), 'Correction')
        service.approve(sid, 'en', 2, user_identity(maintainer), 'Checked against source')
        persist_results(self.prepare(), result)
        row = Translation.objects.get(segment__segment_id=sid, language='en')
        self.assertEqual(row.revisions.count(), 2)
        self.assertEqual(get_public_translation(row.pk)['text'], 'Corrected text.')
        self.assertTrue(get_public_translation(row.pk)['verified'])

    def test_legacy_identity_preserved_for_existing_full_segment(self):
        segment = TafsirSegment.objects.create(entry=self.entry, segment_id='legacy-id',
            segment_order=1, source_arabic=self.entry.source_arabic)
        entries = self.prepare()
        self.assertEqual(entries[0].segments[0].segment_id, 'legacy-id')
        self.assertEqual(persist_results(entries, self.result(entries))['created'], 1)
        self.assertEqual(persist_results(self.prepare(), self.result(entries, 'tr'))['created'], 1)
        self.assertEqual(Translation.objects.filter(segment=segment).count(), 2)
        self.assertEqual(TafsirSegment.objects.count(), 1)

    def test_legacy_partial_segment_rejected(self):
        TafsirSegment.objects.create(entry=self.entry, segment_id='legacy-partial',
            segment_order=1, source_arabic='النص الأول.')
        with self.assertRaisesMessage(Conflict, 'do not cover canonical Arabic'):
            self.prepare()
        self.assertEqual(TafsirSegment.objects.count(), 1)
