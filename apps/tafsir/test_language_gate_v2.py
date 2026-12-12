"""Regression tests for copied source fragments, local prose and calibration diagnostics."""
from unittest import TestCase
from .language_gate import assess_language, has_copied_fragment
from .language_evaluation import evaluate_case, calibration_grid
from verification.errors import InvalidInput

AR = 'يوضح الكاتب أن الصبر لا يعني ترك العمل بل الاستمرار فيه عند الشدة.'
UR = 'مصنف واضح کرتا ہے کہ صبر کا مطلب کام چھوڑ دینا نہیں بلکہ مشکل کے وقت بھی اسے جاری رکھنا ہے۔'
OTHER = 'وهذا كلام عربي مختلف يشرح معنى آخر من معاني الصبر والثبات.'

def ur_score(text):
    return [('ur', .99999), ('ar', .00001)]

class LocalLanguageTests(TestCase):
    def test_copied_paragraph_high_confidence(self):
        with self.assertRaisesRegex(InvalidInput, 'copied Arabic source fragment'):
            assess_language(AR, UR+'\n\n'+AR, 'ur', scorer=ur_score)

    def test_copied_substring_diacritics(self):
        self.assertTrue(has_copied_fragment(AR, UR+' يُوضِحُ الكاتب أن الصبر لا يعني ترك العمل بل الاستمرار فيه.'))

    def test_marked_quote_not_counted(self):
        self.assertEqual(assess_language(AR, '﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ '+UR, 'ur', scorer=ur_score)['status'], 'passed')

    def test_short_common_terms_not_copied(self):
        self.assertFalse(has_copied_fragment(AR, UR+' الصبر لا يعني'))

    def test_noncontiguous_words_not_joined(self):
        self.assertFalse(has_copied_fragment(AR, 'يوضح X الكاتب X أن X الصبر X لا X يعني X ترك X العمل'))

    def test_unrelated_arabic_sentence(self):
        def score(text):
            if text.strip()==OTHER: return [('ar', .99), ('ur', .01)]
            return ur_score(text)
        with self.assertRaisesRegex(InvalidInput, 'local prose'):
            assess_language(AR, UR+' '+OTHER, 'ur', scorer=score)

    def test_uncertain_local_prose_does_not_override(self):
        def score(text):
            if text.strip()==OTHER: return [('ar', .55), ('ur', .45)]
            return ur_score(text)
        self.assertEqual(assess_language(AR, UR+'\n'+OTHER, 'ur', scorer=score)['status'], 'passed')

    def test_sweep_cannot_override_local_block(self):
        def score(text):
            if text.strip()==OTHER: return [('ar', .99), ('ur', .01)]
            return ur_score(text)
        row=dict(source=AR,translation=UR+'\n'+OTHER,target='ur',expected='reject',split='calibration')
        result=evaluate_case(row,score)
        self.assertEqual(result['outcome'],'TN')
        self.assertEqual(result['detected'],'ur')
        self.assertFalse(result['threshold_eligible'])
        self.assertTrue(all(r['FP']==0 for r in calibration_grid([result])))

    def test_hindi_threshold_unchanged(self):
        with self.assertRaisesRegex(InvalidInput, 'expected hi'):
            assess_language(AR, 'लेखक स्पष्ट करता है कि धैर्य का अर्थ काम छोड़ना नहीं है।', 'hi', scorer=lambda _: [('hi',.60),('mr',.40)])

    def test_seed_fragment_regressions(self):
        from pathlib import Path
        from .language_evaluation import load_examples
        from .language_gate import prose_for_detection
        root = Path(__file__).resolve().parents[2]
        rows = load_examples(root/'data/language_eval/seed.jsonl')
        for row in rows:
            if row['category']=='partial_untranslated' or row['expected']=='accept':
                with self.subTest(case=row['id']):
                    self.assertEqual(has_copied_fragment(prose_for_detection(row['source']), prose_for_detection(row['translation'])), row['category']=='partial_untranslated')

    def test_devanagari_extension_integrity(self):
        from pathlib import Path
        from .language_evaluation import load_examples
        root = Path(__file__).resolve().parents[2]
        rows = load_examples(root/'data/language_eval/devanagari_calibration.jsonl')
        self.assertEqual(len(rows),18)
        self.assertEqual({r['actual_language'] for r in rows},{'hi','mr','ne'})
        self.assertTrue(all(r['split']=='calibration' and r['label_status']=='draft' for r in rows))
