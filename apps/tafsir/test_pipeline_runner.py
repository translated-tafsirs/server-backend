"""Offline graph integration tests; require the installed translation extra and CAMeL data."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from importlib.util import find_spec

from django.test import SimpleTestCase
from django.conf import settings as django_settings

from .translation_integration import PreparedEntry, PreparedSegment


@skipUnless(find_spec('tafsir_flow') and find_spec('pocketflow') and find_spec('chonkie')
            and find_spec('camel_tools'), 'Translation dependencies not installed')
class PreparedGraphTests(SimpleTestCase):
    def test_echo_graph_preserves_canonical_segments_and_grouped_ayahs(self):
        from tafsir_flow.settings import TafsirFlowSettings, load_profile
        from tafsir_flow.prompts import PromptLibrary
        from tafsir_flow.llm import EchoLLM
        from .pipeline_runner import translate_entries

        root = django_settings.BASE_DIR / 'translation_pipeline'
        cfg = TafsirFlowSettings.load(root / 'config/pipeline.yaml')
        profile = load_profile(root / 'profiles', 'en')
        prepared = (PreparedEntry('sample', '1:1', 'النص الأول. النص الثاني.',
                                 (('1:1', 'بسم الله'), ('1:2', 'الحمد لله')),
                                 (PreparedSegment('sample:1:1:seg-001', 'النص الأول.', 'prose'),
                                  PreparedSegment('sample:1:1:seg-002', 'النص الثاني.', 'prose'))),)
        with TemporaryDirectory() as directory:
            cfg.output.dir = Path(directory)
            cfg.checkpoint.enabled = False
            result = asyncio.run(translate_entries(prepared, cfg, EchoLLM(), PromptLibrary(root / 'prompts'), profile))
            self.assertTrue((cfg.output.dir / 'run_report.json').exists())
        self.assertTrue(result.echo)
        self.assertEqual([r['segment_id'] for r in result.reports], [s.segment_id for s in prepared[0].segments])
        self.assertEqual([r['translation'] for r in result.reports], [s.text for s in prepared[0].segments])
        self.assertEqual(result.reports[0]['ayah_keys'], ['1:1', '1:2'])

    def test_echo_graph_preserves_overlapping_group_anchors(self):
        import json
        from tafsir_flow.settings import TafsirFlowSettings, load_profile
        from tafsir_flow.prompts import PromptLibrary
        from tafsir_flow.llm import EchoLLM
        from .pipeline_runner import translate_entries

        root = django_settings.BASE_DIR / 'translation_pipeline'
        cfg = TafsirFlowSettings.load(root / 'config/pipeline.yaml')
        profile = load_profile(root / 'profiles', 'en')
        prepared = (
            PreparedEntry('sample', '38:48', 'النص الأول.',
                (('38:48', 'واذكر'), ('38:49', 'هذا ذكر')),
                (PreparedSegment('sample:38:48:seg-001', 'النص الأول.', 'prose'),)),
            PreparedEntry('sample', '38:49', 'النص الثاني.',
                (('38:49', 'هذا ذكر'), ('38:50', 'جنات عدن')),
                (PreparedSegment('sample:38:49:seg-001', 'النص الثاني.', 'prose'),)),
        )
        with TemporaryDirectory() as directory:
            cfg.output.dir = Path(directory)
            cfg.checkpoint.enabled = False
            result = asyncio.run(translate_entries(prepared, cfg, EchoLLM(), PromptLibrary(root / 'prompts'), profile))
            summary = json.loads((cfg.output.dir / 'run_report.json').read_text(encoding='utf-8'))
            data = json.loads(Path(summary['output_file']).read_text(encoding='utf-8'))
        self.assertEqual(data['38:48']['ayah_keys'], ['38:48', '38:49'])
        self.assertEqual(data['38:49']['ayah_keys'], ['38:49', '38:50'])
        self.assertEqual(data['38:50'], '38:49')
        self.assertEqual(len(result.reports), 2)
