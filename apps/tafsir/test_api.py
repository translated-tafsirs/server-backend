"""Tests the read-only Quran and Tafsir content API, including retrieval
of canonical source data and commentary associated with Quranic Ayahs.
"""

from django.test import TestCase

from apps.quran.models import Surah, Ayah
from apps.tafsir.models import (
    TafsirSource,
    TafsirEntry,
    TafsirEntryAyah,
)


class ContentAPITests(TestCase):

    @classmethod
    def setUpTestData(cls):
        surah = Surah.objects.create(
            number=1,
            name_arabic="Test Surah",
            name_english="Test Surah",
            ayah_count=7,
        )

        ayah1 = Ayah.objects.create(
            surah=surah,
            number=1,
            arabic_text="Test text 1",
        )

        ayah2 = Ayah.objects.create(
            surah=surah,
            number=2,
            arabic_text="Test text 2",
        )

        source = TafsirSource.objects.create(
            slug="test-tafsir",
            name="Test Tafsir",
        )

        cls.entry = TafsirEntry.objects.create(
            source=source,
            group_key="1:1-2",
            source_arabic="Test Tafsir passage",
        )

        TafsirEntryAyah.objects.create(
            entry=cls.entry,
            ayah=ayah1,
            position=1,
        )

        TafsirEntryAyah.objects.create(
            entry=cls.entry,
            ayah=ayah2,
            position=2,
        )

    def test_health(self):
        response = self.client.get("/api/v1/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_list_surahs(self):
        response = self.client.get(
            "/api/v1/quran/surahs"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)

    def test_get_surah(self):
        response = self.client.get(
            "/api/v1/quran/surahs/1"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["number"], 1)

    def test_list_surah_ayahs(self):
        response = self.client.get(
            "/api/v1/quran/surahs/1/ayahs"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 2)

    def test_get_ayah(self):
        response = self.client.get(
            "/api/v1/quran/ayah/1/1"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["verse_key"],
            "1:1",
        )

    def test_missing_ayah(self):
        response = self.client.get(
            "/api/v1/quran/ayah/999/1"
        )

        self.assertEqual(response.status_code, 404)

    def test_list_tafsir_sources(self):
        response = self.client.get(
            "/api/v1/tafsir/sources"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()[0]["slug"],
            "test-tafsir",
        )

    def test_get_tafsir_source(self):
        response = self.client.get(
            "/api/v1/tafsir/sources/test-tafsir"
        )

        self.assertEqual(response.status_code, 200)

    def test_grouped_tafsir(self):
        for number in (1, 2):
            response = self.client.get(
                f"/api/v1/tafsir/ayah/1/{number}"
            )

            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json()), 1)

            self.assertEqual(
                response.json()[0]["ayah_keys"],
                ["1:1", "1:2"],
            )

    def test_tafsir_source_filter(self):
        response = self.client.get(
            "/api/v1/tafsir/ayah/1/1",
            {"source": "test-tafsir"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)

    def test_unknown_tafsir_source_filter(self):
        response = self.client.get(
            "/api/v1/tafsir/ayah/1/1",
            {"source": "unknown-source"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_get_tafsir_entry(self):
        response = self.client.get(
            f"/api/v1/tafsir/entries/{self.entry.id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["group_key"],
            "1:1-2",
        )

    def test_invalid_parameter(self):
        response = self.client.get(
            "/api/v1/quran/ayah/invalid/1"
        )

        self.assertEqual(response.status_code, 422)

class SurahPassagesAPITests(TestCase):

    @classmethod
    def setUpTestData(cls):
        surah = Surah.objects.create(
            number=1, name_arabic="Test", name_english="Test", ayah_count=3,
        )
        ayahs = [
            Ayah.objects.create(surah=surah, number=n, arabic_text=f"t{n}")
            for n in (1, 2, 3)
        ]
        source = TafsirSource.objects.create(slug="src", name="Source")

        # Created out of order to check reading order.
        for group, members in (("1:2-3", ayahs[1:]), ("1:1", ayahs[:1])):
            entry = TafsirEntry.objects.create(
                source=source, group_key=group, source_arabic="x",
            )
            for position, ayah in enumerate(members, start=1):
                TafsirEntryAyah.objects.create(
                    entry=entry, ayah=ayah, position=position,
                )

    def test_passages_in_reading_order(self):
        response = self.client.get(
            "/api/v1/tafsir/sources/src/surahs/1/entries"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [p["ayah_keys"] for p in response.json()],
            [["1:1"], ["1:2", "1:3"]],
        )
        self.assertNotIn("source_arabic", response.json()[0])
        self.assertEqual([p["blank"] for p in response.json()], [False, False])

    def test_blank_passage_is_flagged(self):
        TafsirEntry.objects.filter(group_key="1:1").update(source_arabic="")
        response = self.client.get(
            "/api/v1/tafsir/sources/src/surahs/1/entries"
        )
        self.assertEqual([p["blank"] for p in response.json()], [True, False])

    def test_unknown_source(self):
        response = self.client.get(
            "/api/v1/tafsir/sources/nope/surahs/1/entries"
        )
        self.assertEqual(response.status_code, 404)

    def test_passage_counts(self):
        url = "/api/v1/tafsir/sources/src/passage-counts"
        self.assertEqual(self.client.get(url).json(), {"1": 2})
        TafsirEntry.objects.filter(group_key="1:1").update(source_arabic="")
        self.assertEqual(self.client.get(url).json(), {"1": 1})
        TafsirEntry.objects.update(source_arabic="")
        self.assertEqual(self.client.get(url).json(), {})
        self.assertEqual(
            self.client.get("/api/v1/tafsir/sources/nope/passage-counts").status_code, 404
        )
