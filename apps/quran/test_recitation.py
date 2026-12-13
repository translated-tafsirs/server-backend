"""Check canonical audio numbering independently of DB IDs and API credentials."""

from unittest import TestCase

from apps.quran.recitation import recitation_url, RECITATION_BASE, _RANGES


class RecitationURLTests(TestCase):
    def test_known_ayahs(self):
        for key, number in [('1:1', 1), ('1:7', 7), ('2:1', 8),
                            ('2:255', 262), ('112:1', 6222), ('114:6', 6236)]:
            with self.subTest(key=key):
                self.assertEqual(recitation_url(key), f'{RECITATION_BASE}/{number}.mp3')

    def test_all_ayahs_have_unique_consecutive_urls(self):
        urls = [recitation_url(f'{surah}:{ayah}') for surah, (_, count) in _RANGES.items()
                for ayah in range(1, count + 1)]
        self.assertEqual(urls, [f'{RECITATION_BASE}/{i}.mp3' for i in range(1, 6237)])

    def test_invalid_ayahs(self):
        for key in ['0:1', '115:1', '1:0', '1:8', '2:287', '114:7', '1:1:1', '01:1', 'abc', None]:
            with self.subTest(key=key):
                self.assertIsNone(recitation_url(key))
