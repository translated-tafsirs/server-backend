"""Cross-language pipeline persistence, API isolation, malformed payload and concurrency tests."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.db import connection, connections, close_old_connections
from django.test import TestCase, TransactionTestCase
from apps.accounts.models import ReviewerStatus
from apps.accounts.services import apply_for_reviewer
from apps.quran.models import Ayah, Surah
from apps.reviews.models import Translation, TranslationRevision
from apps.tafsir.models import TafsirEntry, TafsirEntryAyah, TafsirSource, TafsirSegment
from apps.tafsir.translation_integration import PipelineResult, prepare_entries, persist_results
from verification.errors import InvalidInput, Conflict

TEXTS = {'en': 'An illustrative translation.', 'tr': 'Örnek bir çeviri.',
         'hi': 'यह एक उदाहरण अनुवाद है।', 'ur': 'یہ ایک نمونہ ترجمہ ہے۔'}


def corpus():
    source = TafsirSource.objects.create(slug='hardening', name='Hardening')
    surah = Surah.objects.create(number=1, name_arabic='الفاتحة', ayah_count=7)
    ayah = Ayah.objects.create(surah=surah, number=1, arabic_text='بسم الله')
    entry = TafsirEntry.objects.create(source=source, group_key='1:1', source_arabic='النص الأول. النص الثاني.')
    TafsirEntryAyah.objects.create(entry=entry, ayah=ayah, position=1)
    return entry


def prepare():
    return prepare_entries(source='hardening', split=lambda _: ['النص الأول.', 'النص الثاني.'], chunk_chars=100)


def payload(entries, lang='en'):
    return PipelineResult('hardening', lang, False, tuple({
        'segment_id': s.segment_id, 'source_arabic': s.text, 'tafsir_source': e.source,
        'group_key': e.group_key, 'ayah_keys': [k for k, _ in e.ayahs], 'language': lang,
        'translation': TEXTS[lang], 'open_problems': [], 'uncertainties': [],
    } for e in entries for s in e.segments))


class HardeningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.entry = corpus()

    def test_multilingual_unicode_roundtrip_public_api(self):
        entries = prepare()
        for lang, text in TEXTS.items():
            with self.subTest(lang=lang):
                self.assertEqual(persist_results(prepare(), payload(entries, lang))['created'], 2)
                r = self.client.get(f'/api/v1/translations/by-entry/{self.entry.pk}', {'language': lang})
                self.assertEqual(r.status_code, 200)
                items = r.json()['items']
                self.assertEqual(len(items), 2)
                for item in items:
                    self.assertEqual(item['text'], text)
                    self.assertEqual(item['language'], lang)
                    self.assertFalse(item['verified'])
                    self.assertNotIn('qa_report', item)
        self.assertEqual(TafsirSegment.objects.count(), 2)
        self.assertEqual(Translation.objects.count(), 8)
        self.assertEqual(TranslationRevision.objects.count(), 8)

    def test_approval_and_permission_isolation_across_languages(self):
        entries = prepare()
        for lang in TEXTS:
            persist_results(entries, payload(entries, lang))
        reviewer = get_user_model().objects.create_user(username='hardening-reviewer')
        maintainer = get_user_model().objects.create_user(username='hardening-maintainer')
        for u in (reviewer, maintainer):
            p = apply_for_reviewer(u, ['tr']); p.status = ReviewerStatus.APPROVED; p.save()
        maintainer.reviewer_profile.languages.update(can_decide=True)
        tr = Translation.objects.filter(language='tr').first()
        hi = Translation.objects.filter(language='hi').first()
        self.client.force_login(reviewer)
        queue = self.client.get('/api/v1/reviews/pending')
        self.assertEqual(queue.status_code, 200)
        self.assertEqual({i['language'] for i in queue.json()['items']}, {'tr'})
        self.assertEqual(self.client.get(f'/api/v1/reviews/translations/{hi.pk}').status_code, 403)
        url = f'/api/v1/reviews/translations/{tr.pk}'
        response = self.client.post(url+'/report', {'version': 1, 'kind': 'issue',
            'description': 'Test correction', 'new_text': 'Düzeltilmiş çeviri.'}, content_type='application/json')
        self.assertEqual(response.status_code, 201)
        self.client.force_login(maintainer)
        self.assertEqual(self.client.post(url+'/approve', {'version': 2, 'comment': 'Test approval'},
            content_type='application/json').status_code, 200)
        before = list(TranslationRevision.objects.order_by('pk').values())
        for lang in TEXTS:
            persist_results(prepare(), payload(entries, lang))
        self.assertEqual(before, list(TranslationRevision.objects.order_by('pk').values()))
        self.client.logout()
        self.assertTrue(self.client.get(f'/api/v1/translations/{tr.pk}').json()['verified'])
        self.assertFalse(self.client.get(f'/api/v1/translations/{hi.pk}').json()['verified'])

    def test_malformed_and_wrong_script_rejected_even_for_rerun(self):
        entries = prepare(); result = payload(entries)
        persist_results(entries, result)
        before = list(TranslationRevision.objects.order_by('pk').values())
        bad_fields = [ {'translation': entries[0].segments[0].text}, {'translation': 'النص العربي فقط'},
            {'translation': '<TAFSIR>leaked text'}, {'translation': '123'}, {'translation': None}, {'open_problems': [{'severity': 'MAJOR'}]},
            {'open_problems': [{'severity': 'major', 'explanation': None}]}, {'extra': object()},
            {'extra': float('nan')}, {'english': 'conflicting'}, {'language': 'tr'},
            {'group_key': '1:2'}, {'ayah_keys': ['1:2']} ]
        for fields in bad_fields:
            with self.subTest(fields=fields), self.assertRaises(InvalidInput):
                persist_results(entries, replace(result, reports=({**result.reports[0], **fields}, result.reports[1])), allow_open_major=True)
        self.assertEqual(before, list(TranslationRevision.objects.order_by('pk').values()))

    def test_missing_duplicate_extra_report_rejected(self):
        entries = prepare(); result = payload(entries)
        for reports in ((), result.reports[:1], result.reports + result.reports[:1],
                        result.reports + ({**result.reports[0], 'segment_id': 'unexpected'},)):
            with self.subTest(reports=len(reports)), self.assertRaises(InvalidInput):
                persist_results(entries, replace(result, reports=reports))
        self.assertFalse(TafsirSegment.objects.exists())

    def test_changed_ayah_source_rejected(self):
        entries = prepare(); result = payload(entries)
        Ayah.objects.update(arabic_text='changed')
        with self.assertRaises(Conflict):
            persist_results(entries, result)
        self.assertFalse(Translation.objects.exists())

    def test_legacy_development_order_rejected_without_mutation(self):
        segment = TafsirSegment.objects.create(entry=self.entry, segment_id='development-test:1:seg-001',
            segment_order=99999, source_arabic=self.entry.source_arabic)
        with self.assertRaisesMessage(Conflict, 'Invalid existing segment identities'):
            prepare()
        segment.refresh_from_db(); self.assertEqual(segment.segment_order, 99999)

    def test_mixed_script_allowed_but_wrong_script_rejected(self):
        entries = prepare(); result = payload(entries, 'hi')
        bad = replace(result, reports=tuple({**r, 'translation': 'English only.'} for r in result.reports))
        with self.assertRaises(InvalidInput):
            persist_results(entries, bad)
        mixed = replace(result, reports=tuple({**r, 'translation': 'अर्थ: الله'} for r in result.reports))
        self.assertEqual(persist_results(entries, mixed)['created'], 2)


@skipUnless(connection.vendor == 'postgresql', 'Requires PostgreSQL row locks')
class ConcurrentPipelineTests(TransactionTestCase):
    def exercise(self, languages):
        corpus(); barrier = Barrier(2)
        def worker(lang):
            close_old_connections()
            try:
                entries = prepare()
                barrier.wait(timeout=10)
                return persist_results(entries, payload(entries, lang))['created']
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as executor:
            counts = list(executor.map(worker, languages))
        self.assertEqual(TafsirSegment.objects.count(), 2)
        self.assertEqual(Translation.objects.count(), 2 * len(set(languages)))
        self.assertEqual(TranslationRevision.objects.count(), 2 * len(set(languages)))
        self.assertEqual(sum(counts), 2 * len(set(languages)))

    def test_same_language_parallel_import(self):
        self.exercise(['en', 'en'])

    def test_different_languages_parallel_import(self):
        self.exercise(['en', 'tr'])
