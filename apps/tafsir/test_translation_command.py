"""Exercise the real management command and Pocket Flow graph with a deterministic
provider double. No network, real API keys, or application database writes.
"""
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from unittest.mock import patch
import json

from django.conf import settings
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from apps.reviews.models import Translation, TranslationRevision
from apps.tafsir.models import TafsirSegment
from apps.tafsir.services import SegmentInput, register_segments
from .test_translation_hardening import corpus


@skipUnless(all(find_spec(name) for name in ('tafsir_flow', 'pocketflow', 'chonkie', 'camel_tools', 'litellm', 'instructor')),
            'Translation dependencies not installed')
class TranslationCommandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.entry = corpus()
        register_segments(tafsir_source='hardening', group_key='1:1',
                          segments=[SegmentInput('النص الأول.'), SegmentInput('النص الثاني.')])

    def setUp(self):
        self.config = settings.BASE_DIR / 'translation_pipeline/config/pipeline.yaml'
        tmp = TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        override = override_settings(BASE_DIR=self.root)
        override.enable(); self.addCleanup(override.disable)

    def provider(self, lang='en', fail_second=False, major=False):
        from tafsir_flow.llm import EchoLLM
        from tafsir_flow.schemas import TafsirTranslation, Critique, ProblemDraft
        translations = {'en': ('The first text.', 'The second text.'),
                        'tr': ('Birinci metin.', 'İkinci metin.')}
        class ScriptedProvider(EchoLLM):
            echo = False
            calls = []
            def model_id(self, logical_name):
                return 'scripted-test-v1' + ('-major' if major else '')
            async def structured(self, spec, prompt, response_model):
                if response_model is TafsirTranslation:
                    # Look only at the source block; the verse/context can contain both texts.
                    source = prompt.split('<tafsir>', 1)[1].split('</tafsir>', 1)[0].strip()
                    self.calls.append(source)
                    second = source == 'النص الثاني.'
                    if second and fail_second:
                        raise TimeoutError('Injected provider timeout')
                    return TafsirTranslation(translation=translations[lang][int(second)])
                if response_model is Critique and major:
                    quote = prompt.split('<translation>', 1)[1].split('</translation>', 1)[0].strip()
                    return Critique(problems=[ProblemDraft(kind='faithfulness', severity='major',
                                         quote=quote, explanation='Injected unresolved major finding')])
                return await super().structured(spec, prompt, response_model)
        return ScriptedProvider()

    def run_command(self, lang='en', **kwargs):
        output = StringIO()
        call_command('translate_tafsir', source='hardening', profile=lang,
                     config=self.config, stdout=output, **kwargs)
        return output.getvalue()

    def test_dry_run_never_registers_or_creates_real_artifacts(self):
        before = list(TafsirSegment.objects.values())
        with patch('tafsir_flow.llm.LLMService.from_config', side_effect=AssertionError('Live provider called')):
            self.assertIn('Dry run complete', self.run_command(dry_run=True))
        self.assertFalse(Translation.objects.exists())
        self.assertEqual(before, list(TafsirSegment.objects.values()))
        self.assertFalse((self.root / 'storage').exists())

    def test_real_graph_multilingual_command_and_api(self):
        for lang in ('en', 'tr'):
            provider = self.provider(lang)
            with patch('tafsir_flow.llm.LLMService.from_config', return_value=provider):
                self.assertIn("'created': 2", self.run_command(lang))
            manifest = self.root / 'storage/translation_pipeline/hardening' / lang / 'segment_results.json'
            result = json.loads(manifest.read_text(encoding='utf-8'))
            self.assertEqual(result['language'], lang)
            self.assertFalse(result['echo'])
            self.assertEqual(len(result['segments']), 2)
            run_id = result['segments'][0]['generation_run_id']
            audit_dir = manifest.parent / 'runs' / run_id
            self.assertEqual(json.loads((audit_dir/'job.json').read_text())['status'], 'completed')
            self.assertTrue((audit_dir/'run_report.json').exists())
            self.assertEqual(
                json.loads(
                    (audit_dir / "segment_results.json").read_text(
                        encoding="utf-8"
                    )
                ),
                result,
            )
            response = self.client.get(f'/api/v1/translations/by-entry/{self.entry.pk}', {'language': lang})
            self.assertEqual(response.status_code, 200)
            self.assertEqual([i['text'] for i in response.json()['items']], [r['translation'] for r in result['segments']])
            self.assertTrue(all(not i['verified'] for i in response.json()['items']))
        self.assertEqual(Translation.objects.count(), 4)
        self.assertEqual(TafsirSegment.objects.count(), 2)

    def test_partial_provider_failure_then_cached_recovery(self):
        failing = self.provider(fail_second=True)
        with patch('tafsir_flow.llm.LLMService.from_config', return_value=failing):
            with self.assertRaisesMessage(CommandError, 'translator:'):
                self.run_command()
        self.assertCountEqual(failing.calls, ['النص الأول.', 'النص الثاني.'])
        self.assertFalse(Translation.objects.exists())
        recovered = self.provider()
        with patch('tafsir_flow.llm.LLMService.from_config', return_value=recovered):
            self.assertIn("'created': 2", self.run_command())
        self.assertEqual(recovered.calls, ['النص الثاني.'])
        self.assertEqual(TranslationRevision.objects.count(), 2)
        rerun = self.provider()
        with patch('tafsir_flow.llm.LLMService.from_config', return_value=rerun):
            self.assertIn("'existing': 2", self.run_command())
        self.assertEqual(rerun.calls, [])
        self.assertEqual(TranslationRevision.objects.count(), 2)

    def test_unresolved_major_never_registers_by_default(self):
        with patch('tafsir_flow.llm.LLMService.from_config', return_value=self.provider(major=True)):
            with self.assertRaisesMessage(CommandError, 'Unresolved major finding'):
                self.run_command()
        self.assertFalse(Translation.objects.exists())
        manifest = self.root / 'storage/translation_pipeline/hardening/en/segment_results.json'
        self.assertTrue(manifest.exists())
        result = json.loads(manifest.read_text(encoding='utf-8'))
        self.assertTrue(any(p['severity'] == 'major' for r in result['segments'] for p in r['open_problems']))

    def test_same_language_file_lock_blocks_before_provider_call(self):
        from filelock import FileLock
        directory = self.root / 'storage/translation_pipeline/hardening/en'
        directory.mkdir(parents=True)
        with FileLock(str(directory / '.run.lock')):
            with patch('tafsir_flow.llm.LLMService.from_config', side_effect=AssertionError('Live provider called')):
                with self.assertRaisesMessage(CommandError, 'Another translation job'):
                    self.run_command()
        self.assertFalse(Translation.objects.exists())
