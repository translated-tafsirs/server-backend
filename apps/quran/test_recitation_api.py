"""The reader's passage player gets its audio from one endpoint; verse
responses no longer carry it. No Quran Foundation credentials needed."""
from django.test import TestCase

from .models import Ayah, Surah

BASE = 'https://cdn.islamic.network/quran/audio/128/ar.alafasy'


class RecitationAPITests(TestCase):
    def test_passage_recitation(self):
        response = self.client.get('/api/v1/quran/surahs/2/recitation', {'from_ayah': 255, 'to_ayah': 257})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual((body['reciter'], body['provider']), ('Mishary Rashid Alafasy', 'Al Quran Cloud'))
        self.assertEqual(body['ayahs'], [
            {'verse_key': '2:255', 'url': f'{BASE}/262.mp3'},
            {'verse_key': '2:256', 'url': f'{BASE}/263.mp3'},
            {'verse_key': '2:257', 'url': f'{BASE}/264.mp3'},
        ])

    def test_whole_surah_by_default(self):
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
        self.assertNotIn('audio_url', self.client.get('/api/v1/quran/ayah/2/255').json())
        self.assertNotIn('audio_url', self.client.get('/api/v1/quran/surahs/2/ayahs').json()[0])
