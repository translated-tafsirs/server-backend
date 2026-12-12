"""Regression tests for canonical quote exemptions and per-run audit records."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
import json
from verification.errors import InvalidInput
from .language_gate import assess_language
from .quotation_validation import quotation_index
from .run_audit import RunAudit, quota_failure

AR='يوضح الكاتب أن الصبر لا يعني ترك العمل بل الاستمرار فيه عند الشدة.'
UR='مصنف واضح کرتا ہے کہ صبر کا مطلب کام چھوڑ دینا نہیں بلکہ مشکل کے وقت بھی اسے جاری رکھنا ہے۔'
Q='قُلْ هُوَ اللَّهُ أَحَدٌ'

class QuotationTests(TestCase):
    def score(self, text):
        self.assertNotIn('﴿',text)
        return [('ur',.99),('ar',.01)]
    def test_valid_canonical_quote(self):
        self.assertEqual(assess_language(AR,f'﴿{Q}﴾ {UR}','ur',scorer=self.score)['status'],'passed')
    def test_fake_quote_cannot_hide_arabic(self):
        with self.assertRaisesRegex(InvalidInput,'unrecognized Quran quotation'):
            assess_language(AR,f'﴿{AR}﴾ {UR}','ur',scorer=self.score)
    def test_unmatched_quote(self):
        with self.assertRaisesRegex(InvalidInput,'unmatched'):
            assess_language(AR,f'﴿{AR} {UR}','ur',scorer=self.score)
    def test_injected_database_verifier(self):
        with self.assertRaisesRegex(InvalidInput,'unrecognized'):
            assess_language(AR,f'﴿{Q}﴾ {UR}','ur',scorer=self.score,quote_verifier=lambda _:False)
    def test_quote_index(self):
        verify=quotation_index([Q])
        self.assertTrue(verify('قل هو الله أحد'))
        self.assertFalse(verify('قل هو الله أحد English'))
        self.assertFalse(verify('قل هو'))

class AuditTests(TestCase):
    def test_separate_run_records(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'profiles').mkdir(); (root/'prompts').mkdir()
            for name in ['pipeline.yaml','llm.yaml','profiles/en.yaml','prompts/translator.prompt']:
                (root/name).write_text('secret-content',encoding='utf8')
            cfg=SimpleNamespace(root=root,llm=SimpleNamespace(config_path=root/'llm.yaml'),checkpoint=SimpleNamespace(fresh=False))
            kwargs=dict(source='test',language='en',config=root/'pipeline.yaml',cfg=cfg,group_keys=['1:1'],limit=None,screening=False)
            one=RunAudit(root,**kwargs); two=RunAudit(root,**kwargs)
            one.results({'segments':[]}); one.finish('completed',registration={'created':1}); two.finish('quota_blocked')
            self.assertNotEqual(one.path,two.path)
            self.assertEqual(json.loads((one.path/'job.json').read_text())['status'],'completed')
            self.assertFalse((two.path/'segment_results.json').exists())
            self.assertNotIn('secret-content',(one.path/'job.json').read_text())
    def test_quota_classifier(self):
        self.assertTrue(quota_failure(RuntimeError('Instructor: RESOURCE_EXHAUSTED')))
        self.assertFalse(quota_failure(RuntimeError('Invalid source')))

class RoutingFingerprintTests(TestCase):
    def test_routing_configuration_changes_cache_identity(self):
        # Import the pure helper without importing the optional Pocket Flow graph.
        from importlib.util import spec_from_file_location, module_from_spec
        path=Path(__file__).resolve().parents[2]/'translation_pipeline/src/tafsir_flow/routing_identity.py'
        spec=spec_from_file_location('routing_identity_test',path)
        module=module_from_spec(spec); spec.loader.exec_module(module)
        routing_fingerprint=module.routing_fingerprint
        cfg={'model_list':[{'model_name':'critic','litellm_params':{'model':'example/a','api_key':'secret','max_tokens':8000}}], 'router_settings':{'fallbacks':[]}}
        import copy
        changed=copy.deepcopy(cfg); changed['model_list'][0]['litellm_params']['api_key']='different'
        self.assertEqual(routing_fingerprint(cfg),routing_fingerprint(changed))
        changed['model_list'][0]['litellm_params']['max_tokens']=16000
        self.assertNotEqual(routing_fingerprint(cfg),routing_fingerprint(changed))
        changed=copy.deepcopy(cfg); changed['router_settings']['fallbacks']=[{'critic':['other']}]
        self.assertNotEqual(routing_fingerprint(cfg),routing_fingerprint(changed))
