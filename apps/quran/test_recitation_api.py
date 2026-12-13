"""Verify that local Quran endpoints expose audio without QF credentials."""
from django.test import TestCase
from unittest.mock import patch

from .models import Ayah, Surah


class RecitationAPITests(TestCase):
    @patch("apps.quran.recitation.qul_index", return_value={})
    def test_local_ayah_and_surah_list(self, _index):
        surah = Surah.objects.create(number=2, name_arabic='البقرة', ayah_count=286)
        Ayah.objects.create(surah=surah, number=255, arabic_text='آية')
        url = 'https://cdn.islamic.network/quran/audio/128/ar.alafasy/262.mp3'
        response = self.client.get('/api/v1/quran/ayah/2/255')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['audio_url'], url)
        self.assertEqual(response.json()['audio_segments'], [])
        self.assertEqual(response.json()['audio_source'], 'alquran_cloud')
        response = self.client.get('/api/v1/quran/surahs/2/ayahs')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]['audio_url'], url)

    @patch("apps.quran.recitation.qul_index", return_value={"1:1": {
        "audio_url": "https://example.test/qul.mp3", "audio_segments": [[1, 0, 300]],
        "audio_source": "qul"}})
    def test_qul_audio_and_segments(self, _index):
        surah = Surah.objects.create(number=1, name_arabic='الفاتحة', ayah_count=7)
        Ayah.objects.create(surah=surah, number=1, arabic_text='بسم')
        for path in ['/api/v1/quran/ayah/1/1', '/api/v1/quran/surahs/1/ayahs']:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            data = response.json()
            if isinstance(data, list):
                data = data[0]
            self.assertEqual(data['audio_url'], 'https://example.test/qul.mp3')
            self.assertEqual(data['audio_segments'], [[1, 0, 300]])
            self.assertEqual(data['audio_source'], 'qul')
