"""Verify the browser-to-command adapter, explicit live consent, and local isolation."""
from unittest.mock import patch
from django.core.management import CommandError
from django.test import Client, TestCase, override_settings
from apps.quran.models import Ayah
from apps.reviews.models import TranslationRevision
from .models import TafsirEntry, TafsirEntryAyah
from .test_translation_hardening import corpus


@override_settings(ROOT_URLCONF='config.workbench_urls', WORKBENCH_ENABLED=True,
                   ALLOWED_HOSTS=['testserver', 'localhost', '127.0.0.1'])
class WorkbenchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        entry = corpus()
        other_ayah = Ayah.objects.create(surah_id=1, number=2, arabic_text='الحمد لله')
        TafsirEntryAyah.objects.create(entry=entry, ayah=other_ayah, position=2)
        other = TafsirEntry.objects.create(source=entry.source, group_key='1:2', source_arabic='شرح آخر')
        TafsirEntryAyah.objects.create(entry=other, ayah=other_ayah, position=1)

    def selection(self, **kwargs):
        return dict(source='hardening', surah='1', ayah='2', language='ur', **kwargs)

    def test_load_overlapping_groups(self):
        response = self.client.get('/', self.selection())
        self.assertContains(response, 'Group 1:1')
        self.assertContains(response, 'Group 1:2')
        self.assertContains(response, 'Urdu (draft)')

    @patch('apps.tafsir.workbench.call_command')
    def test_dry_run_passes_exact_groups(self, command):
        response = self.client.post('/', self.selection(mode='dry'))
        self.assertContains(response, 'Dry run complete')
        self.assertEqual(command.call_args.args, ('translate_tafsir',))
        self.assertEqual(command.call_args.kwargs['group_key'], ['1:1','1:2'])
        self.assertTrue(command.call_args.kwargs['dry_run'])
        self.assertTrue(command.call_args.kwargs['no_color'])
        self.assertFalse(TranslationRevision.objects.exists())

    @patch('apps.tafsir.workbench.call_command')
    def test_live_requires_confirmation(self, command):
        self.assertEqual(self.client.post('/', self.selection(mode='live')).status_code, 400)
        command.assert_not_called()
        self.assertEqual(self.client.post('/', self.selection(mode='live',confirm_live='yes')).status_code, 200)
        self.assertFalse(command.call_args.kwargs['dry_run'])

    @patch('apps.tafsir.workbench.call_command')
    def test_csrf(self, command):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post('/', self.selection(mode='dry')).status_code, 403)
        command.assert_not_called()
        self.assertEqual(client.get('/', self.selection()).status_code, 200)
        cookie = client.cookies['csrftoken'].value
        self.assertEqual(client.post('/', {**self.selection(mode='dry'), 'csrfmiddlewaretoken': cookie}).status_code, 200)

    @patch('apps.tafsir.workbench.call_command')
    def test_nonlocal_and_disabled(self, command):
        self.assertEqual(self.client.post('/', self.selection(mode='dry'), REMOTE_ADDR='192.0.2.10').status_code, 403)
        with override_settings(WORKBENCH_ENABLED=False):
            self.assertEqual(self.client.get('/').status_code, 403)
        command.assert_not_called()

    @patch('apps.tafsir.workbench.call_command', side_effect=CommandError('429 quota secret-token'))
    def test_quota_message_redacted(self, command):
        response = self.client.post('/', self.selection(mode='live', confirm_live='yes'))
        self.assertContains(response, 'Provider quota', status_code=422)
        self.assertNotContains(response, 'secret-token', status_code=422)

    @patch('apps.tafsir.workbench.call_command')
    def test_invalid_inputs_and_large_passage(self, command):
        for field, value in [('source','../bad'), ('ayah','999'), ('language','../../bad'), ('surah','9999999999999999')]:
            data = self.selection(mode='dry'); data[field] = value
            self.assertEqual(self.client.post('/', data).status_code, 400)
        TafsirEntry.objects.filter(group_key='1:1').update(source_arabic='ا'*20001)
        self.assertEqual(self.client.post('/', self.selection(mode='dry')).status_code, 400)
        command.assert_not_called()

    def test_not_mounted_in_normal_urls(self):
        with override_settings(ROOT_URLCONF='config.urls'):
            self.assertEqual(self.client.get('/').status_code, 404)

    def test_stored_revision_display_escapes_generated_html(self):
        from .test_translation_hardening import payload
        from .translation_integration import persist_results, prepare_entries
        from dataclasses import replace
        planned = prepare_entries(source='hardening', split=lambda text: [text], chunk_chars=100, group_keys=['1:1'])
        result = payload(planned, 'ur')
        reports = tuple({**r, 'translation': r['translation'] + ' <script>alert(1)</script>'} for r in result.reports)
        persist_results(planned, replace(result, reports=reports))
        response = self.client.get('/', self.selection())
        self.assertContains(response, 'Revision 1')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, 'pending')
