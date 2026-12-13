"""The reader's passage player gets its audio from one endpoint: one file per
ayah with QUL's word timings when the QUL export is installed, otherwise the
Al Quran Cloud CDN with none. Verse responses carry no audio."""
from unittest.mock import patch

from django.test import TestCase

from .models import Ayah, Surah

BASE = 'https://cdn.islamic.network/quran/audio/128/ar.alafasy'
QUL = {'1:1': {'audio_url': 'https://example.test/qul.mp3', 'audio_segments': [[1, 0, 300], [2, 300, 700]],
               'audio_source': 'qul'}}


class RecitationAPITests(TestCase):
    @patch('apps.quran.recitation.qul_index', return_value={})
    def test_cdn_fallback_has_no_timings(self, _index):
        body = self.client.get('/api/v1/quran/surahs/2/recitation', {'from_ayah': 255, 'to_ayah': 256}).json()
        self.assertEqual(body['reciter'], 'Mishary Rashid Alafasy')
        self.assertEqual(body['credits'], [{'name': 'Al Quran Cloud', 'url': 'https://alquran.cloud/cdn'}])
        self.assertEqual(body['ayahs'], [
            {'verse_key': '2:255', 'url': f'{BASE}/262.mp3', 'segments': [], 'source': 'alquran_cloud', 'start_ms': None, 'end_ms': None},
            {'verse_key': '2:256', 'url': f'{BASE}/263.mp3', 'segments': [], 'source': 'alquran_cloud', 'start_ms': None, 'end_ms': None},
        ])

    @patch('apps.quran.recitation.qul_index', return_value=QUL)
    def test_qul_audio_and_word_timings(self, _index):
        body = self.client.get('/api/v1/quran/surahs/1/recitation', {'from_ayah': 1, 'to_ayah': 2}).json()
        self.assertEqual(body['ayahs'][0], {'verse_key': '1:1', 'url': 'https://example.test/qul.mp3',
                                            'segments': [[1, 0, 300], [2, 300, 700]], 'source': 'qul',
                                            'start_ms': None, 'end_ms': None})
        self.assertEqual(body['ayahs'][1]['source'], 'alquran_cloud')
        # a credit for each source actually used
        self.assertEqual([c['name'] for c in body['credits']], ['QUL', 'Al Quran Cloud'])

    @patch('apps.quran.recitation.qul_index', return_value={})
    def test_whole_surah_by_default(self, _index):
        body = self.client.get('/api/v1/quran/surahs/1/recitation').json()
        self.assertEqual([a['verse_key'] for a in body['ayahs']], [f'1:{n}' for n in range(1, 8)])

    def test_bad_requests(self):
        self.assertEqual(self.client.get('/api/v1/quran/surahs/115/recitation').status_code, 404)
        for params in ({'from_ayah': 0}, {'from_ayah': 5, 'to_ayah': 4}, {'to_ayah': 8}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get('/api/v1/quran/surahs/1/recitation', params).status_code, 400)

    def test_ayah_responses_have_no_audio(self):
        surah = Surah.objects.create(number=2, name_arabic='البقرة', ayah_count=286)
        Ayah.objects.create(surah=surah, number=255, arabic_text='آية')
        for path in ('/api/v1/quran/ayah/2/255', '/api/v1/quran/surahs/2/ayahs'):
            data = self.client.get(path).json()
            data = data[0] if isinstance(data, list) else data
            self.assertFalse({'audio_url', 'audio_segments', 'audio_source'} & set(data), path)
