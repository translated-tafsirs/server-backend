"""Verify that local Quran endpoints expose audio without QF credentials."""
from django.test import TestCase

from .models import Ayah, Surah


class RecitationAPITests(TestCase):
    def test_local_ayah_and_surah_list(self):
        surah = Surah.objects.create(number=2, name_arabic='البقرة', ayah_count=286)
        Ayah.objects.create(surah=surah, number=255, arabic_text='آية')
        url = 'https://cdn.islamic.network/quran/audio/128/ar.alafasy/262.mp3'
        response = self.client.get('/api/v1/quran/ayah/2/255')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['audio_url'], url)
        response = self.client.get('/api/v1/quran/surahs/2/ayahs')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]['audio_url'], url)
