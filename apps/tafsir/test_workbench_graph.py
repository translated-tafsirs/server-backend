"""Optional browser-to-real-Pocket-Flow tests; uses EchoLLM, never remote APIs."""
from importlib.util import find_spec
from unittest import skipUnless
from unittest.mock import patch
from django.test import TestCase, override_settings
from apps.reviews.models import Translation
from .models import TafsirSegment
from .test_translation_hardening import corpus


@skipUnless(all(find_spec(n) for n in ('tafsir_flow','pocketflow','chonkie','camel_tools','litellm','instructor')), 'Translation dependencies unavailable')
@override_settings(ROOT_URLCONF='config.workbench_urls', WORKBENCH_ENABLED=True, ALLOWED_HOSTS=['testserver'])
class WorkbenchGraphTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        corpus()

    def test_four_profiles_through_browser_real_dry_graph(self):
        with patch('tafsir_flow.llm.LLMService.from_config', side_effect=AssertionError('Live provider called')):
            for code in ('en', 'tr', 'hi', 'ur'):
                with self.subTest(code=code):
                    response = self.client.post('/', {'source':'hardening','surah':'1','ayah':'1','language':code,'mode':'dry'})
                    self.assertContains(response, 'Dry run complete')
                    self.assertFalse(Translation.objects.exists())
                    self.assertFalse(TafsirSegment.objects.exists())

    def test_live_hindi_urdu_command_gate_and_database(self):
        from pathlib import Path
        from shutil import copytree
        from tempfile import TemporaryDirectory
        from django.conf import settings
        from apps.reviews.models import TranslationRevision
        from verification.errors import InvalidInput
        from tafsir_flow.llm import EchoLLM
        from tafsir_flow.schemas import TafsirTranslation
        texts = {'hi': 'यह पहला पाठ है और यह दूसरा पाठ है।',
                 'ur': 'یہ پہلی عبارت ہے اور یہ دوسری عبارت ہے۔'}
        pipeline = settings.BASE_DIR / 'translation_pipeline'
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for folder in ('config', 'profiles', 'prompts'):
                copytree(pipeline / folder, root / 'translation_pipeline' / folder)
            with override_settings(BASE_DIR=root):
                for code, text in texts.items():
                    with self.subTest(code=code):
                        class Provider(EchoLLM):
                            echo = False
                            def model_id(self, logical_name):
                                return 'workbench-test-v1'
                            async def structured(self, spec, prompt, response_model):
                                if response_model is TafsirTranslation:
                                    return TafsirTranslation(translation=text)
                                return await super().structured(spec, prompt, response_model)
                        selection = {'source':'hardening','surah':'1','ayah':'1','language':code,
                                     'mode':'live','confirm_live':'yes'}
                        # Detector double: prove the mandatory gate blocks a wrong
                        # language before persistence, then reuses cached generation.
                        with patch('tafsir_flow.llm.LLMService.from_config', return_value=Provider()), \
                             patch('apps.tafsir.language_gate.detector'), \
                             patch('apps.tafsir.language_gate.assess_language', side_effect=InvalidInput('Language gate: rejected')):
                            self.assertContains(self.client.post('/', selection), 'Language screening blocked', status_code=422)
                        self.assertFalse(Translation.objects.filter(language=code).exists())
                        evidence = {'detector':'lingua','target':code,'detected':code,'status':'passed'}
                        with patch('tafsir_flow.llm.LLMService.from_config', return_value=Provider()), \
                             patch('apps.tafsir.language_gate.detector'), \
                             patch('apps.tafsir.language_gate.assess_language', return_value=evidence):
                            self.assertContains(self.client.post('/', selection), 'Command completed')
                        revision = TranslationRevision.objects.get(translation__language=code)
                        self.assertEqual(revision.status, 'pending')
                        self.assertEqual(revision.qa_report['language_identification'], evidence)
