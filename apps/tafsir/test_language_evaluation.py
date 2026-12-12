"""Check benchmark data integrity, metric denominators and real gate decision plumbing."""
from pathlib import Path
from unittest import TestCase
from apps.tafsir.language_evaluation import load_examples,evaluate_case,metrics,calibration_grid,report
from verification.errors import InvalidInput


class LanguageEvaluationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=load_examples(Path(__file__).resolve().parents[2]/'data/language_eval/seed.jsonl')

    def test_dataset_integrity(self):
        self.assertEqual(len(self.rows),158)
        for split in ('calibration','holdout'):
            subset=[r for r in self.rows if r['split']==split]
            self.assertEqual(len(subset),79)
            self.assertEqual({r['target'] for r in subset},{'en','tr','hi','ur'})

    def test_real_gate_with_deterministic_scorer(self):
        good=next(r for r in self.rows if r['category']=='valid_prose' and r['target']=='ur')
        self.assertEqual(evaluate_case(good,lambda t:[('ur',.95),('ar',.05)])['outcome'],'TP')
        self.assertEqual(evaluate_case(good,lambda t:[('ar',.95),('ur',.05)])['outcome'],'FN')
        bad=next(r for r in self.rows if r['category']=='partial_untranslated')
        self.assertEqual(evaluate_case(bad,lambda t:[('ur',.95),('ar',.05)])['outcome'],'TN')
        echo=next(r for r in self.rows if r['category']=='diacritic_echo')
        self.assertEqual(evaluate_case(echo,lambda t:self.fail('Echo reached detector'))['outcome'],'TN')
        short=next(r for r in self.rows if r['category']=='short_ambiguous')
        self.assertEqual(evaluate_case(short,lambda t:self.fail('Short text reached detector'))['outcome'],'TN')

    def test_metrics(self):
        m=metrics([{'outcome':x} for x in ['TP','TN','FP','FP','FN']])
        self.assertEqual(m['false_accept_rate'],2/3)
        self.assertEqual(m['false_reject_rate'],1/2)
        self.assertIsNone(metrics([])['accuracy'])

    def test_holdout_sweep_rejected(self):
        with self.assertRaises(ValueError): calibration_grid([{'split':'holdout'}])

    def test_calibration_grid_does_not_accept_echo(self):
        rows=[r for r in self.rows if r['split']=='calibration' and r['category']=='source_echo']
        p=report(rows,lambda t:self.fail('Echo reached detector'),sweep=True)
        self.assertEqual(len(p['calibration_grid']),45)
        self.assertTrue(all(r['FP']==0 for r in p['calibration_grid']))

    def test_missing_detector_is_not_counted_as_rejection(self):
        row=next(r for r in self.rows if r['category']=='valid_prose')
        def fail(text): raise InvalidInput('Install requirements-language.txt to use language identification.')
        with self.assertRaises(InvalidInput): evaluate_case(row,fail)
