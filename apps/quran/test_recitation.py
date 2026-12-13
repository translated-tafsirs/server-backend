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


class QULRecitationTests(TestCase):
    def test_qul_audio_and_timings_are_returned_together(self):
        from unittest.mock import patch
        from apps.quran.recitation import recitation_data
        row = {'audio_url': 'https://example.test/qul/001001.mp3',
               'audio_segments': [[1, 100, 900]], 'audio_source': 'qul'}
        with patch('apps.quran.recitation.qul_index', return_value={'1:1': row}):
            self.assertEqual(recitation_data('1:1'), row)
            self.assertEqual(recitation_data('1:2'), {
                'audio_url': f'{RECITATION_BASE}/2.mp3', 'audio_segments': [],
                'audio_source': 'alquran_cloud'})
            self.assertIsNone(recitation_data('0:1')['audio_url'])

    def test_documented_json_format_and_invalid_rows(self):
        import json
        import tempfile
        from pathlib import Path
        from apps.quran.recitation import load_qul
        valid = {'surah_number': 1, 'ayah_number': 1,
                 'audio_url': 'https://example.test/001001.mp3', 'duration': 4,
                 'segments': [[1, 100, 900], [2, 900, 2000], [1, 2000, 3000]]}
        rows = {'1:1': valid, '1:2': {**valid, 'ayah_number': 2, 'segments': [[2, 0, 100]]},
                '1:3': {**valid, 'ayah_number': 3, 'audio_url': 'javascript:alert(1)'},
                '1:4': valid, '1:9': valid}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'recitation.json'
            path.write_text(json.dumps(rows), encoding='utf-8')
            data = load_qul(path)
        self.assertEqual(set(data), {'1:1', '1:2'})
        self.assertEqual(data['1:1']['audio_segments'], valid['segments'])
        self.assertEqual(data['1:2']['audio_segments'], [])

    def test_malformed_segments_are_not_used(self):
        from apps.quran.recitation import _segments
        for segments in [None, [[0, 0, 1]], [[1, -1, 3]], [[1, 5, 2]],
                         [[1, 0, 5], [3, 5, 6]], [[1, 4, 5], [2, 0, 4]],
                         [[True, 0, 1]], [[1, 0, 1.5]]]:
            self.assertEqual(_segments(segments), [])
