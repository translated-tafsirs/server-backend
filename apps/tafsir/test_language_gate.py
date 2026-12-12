"""Exercise source-echo rejection, ambiguous scores and real detector smoke cases."""
from importlib.util import find_spec
from unittest import TestCase, skipUnless
from apps.tafsir.language_gate import assess_language, normalized_echo
from verification.errors import InvalidInput

AR = 'إن الله رحيم بعباده ويهدي من يشاء إلى الصراط المستقيم.'
UR = 'بے شک اللہ اپنے بندوں پر رحم کرنے والا ہے اور جسے چاہتا ہے سیدھا راستہ دکھاتا ہے۔'
HI = 'अल्लाह अपने बंदों पर दया करता है और जिसे चाहता है उसे सीधा रास्ता दिखाता है।'


class LanguageGateTests(TestCase):
    def test_normalized_echo(self):
        self.assertEqual(normalized_echo('إِنَّ اللَّهَ رَحِيمٌ'), normalized_echo('إن الله رحيم!'))
        with self.assertRaisesRegex(InvalidInput, 'source echo'):
            assess_language('إِنَّ اللَّهَ رَحِيمٌ', 'إن الله رحيم!', 'ur', scorer=lambda _: self.fail('scored echo'))

    def test_wrong_language(self):
        with self.assertRaisesRegex(InvalidInput, 'expected ur, detected ar'):
            assess_language(AR, 'الرحمة من صفات الله وهو أرحم الراحمين.', 'ur', scorer=lambda _: [('ar', .95), ('ur', .05)])

    def test_ambiguous(self):
        with self.assertRaisesRegex(InvalidInput, 'expected ur, detected ur'):
            assess_language(AR, UR, 'ur', scorer=lambda _: [('ur', .55), ('ar', .45)])

    def test_short(self):
        with self.assertRaisesRegex(InvalidInput, 'insufficient prose'):
            assess_language(AR, 'اللہ', 'ur')

    def test_quotes_retained_in_translation_not_classifier(self):
        def scorer(text):
            self.assertNotIn('قُلْ', text)
            self.assertIn('بندوں', text)
            return [('ur', .94), ('ar', .06)]
        result = assess_language(AR, '﴿قُلْ هُوَ اللَّهُ أَحَدٌ﴾ ' + UR, 'ur', scorer=scorer)
        self.assertEqual(result['status'], 'passed')

    @skipUnless(find_spec('lingua'), 'Install requirements-language.txt')
    def test_real_detector(self):
        for text, code in [(UR, 'ur'), (HI, 'hi'), ('This passage explains the meaning of the original Arabic text in plain language.', 'en'), ('Bu açıklama, Arapça metnin anlamını okuyucuya anlaşılır bir dille aktarmaktadır.', 'tr')]:
            with self.subTest(code=code):
                self.assertEqual(assess_language(AR, text, code)['detected'], code)
        with self.assertRaises(InvalidInput):
            assess_language(AR, 'الرحمة من صفات الله وهو أرحم الراحمين.', 'ur')

    def test_profiles_have_required_keys(self):
        from pathlib import Path
        import yaml
        root = Path(__file__).resolve().parents[2] / 'translation_pipeline/profiles'
        for code in ('hi', 'ur'):
            with self.subTest(code=code):
                profile = yaml.safe_load((root / f'{code}.yaml').read_text(encoding='utf-8'))
                self.assertEqual(profile['code'], code)
                self.assertTrue(all(key in profile for key in ('name','register','honorifics','fixed','style')))
                self.assertIsInstance(profile['fixed']['سنة'], list)
