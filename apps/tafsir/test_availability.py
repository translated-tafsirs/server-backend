"""The tafsir API says which tafsirs and passages the person asking can read
in a language: released or approved translations, plus a reviewer's own
languages. The reader's tafsir menu and the surah pages use this."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import ReviewerStatus
from apps.accounts.services import apply_for_reviewer
from apps.quran.models import Ayah, Surah
from apps.reviews.models import TranslationRelease, TranslationRevision
from apps.reviews.services import get_verification_service
from apps.tafsir.models import TafsirEntry, TafsirEntryAyah, TafsirSource
from apps.tafsir.services import SegmentInput, register_segments


class AvailabilityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        surah = Surah.objects.create(number=1, name_arabic="الفاتحة", name_english="Al-Fatihah", ayah_count=7)
        ayahs = {n: Ayah.objects.create(surah=surah, number=n, arabic_text="آية") for n in (1, 2, 3)}
        service = get_verification_service()
        cls.sources, cls.ids = {}, {}
        for slug in ("saadi", "kathir"):
            source = TafsirSource.objects.create(slug=slug, name=slug.title())
            cls.sources[slug] = source
            for n in (1, 2, 3):
                text = "" if n == 3 else "نص"  # 1:3 is blank: nothing to translate
                entry = TafsirEntry.objects.create(source=source, group_key=f"1:{n}", source_arabic=text)
                TafsirEntryAyah.objects.create(entry=entry, ayah=ayahs[n], position=1)
                if not text:
                    continue
                segment = register_segments(tafsir_source=slug, group_key=f"1:{n}", segments=[SegmentInput(text)])[0]
                cls.ids[slug, n] = service.register({
                    "segment_id": segment.segment_id, "source_arabic": text, "language": "ha",
                    "translation": f"{slug} {n}", "overall_risk": "low",
                }).id
        cls.reviewer = get_user_model().objects.create_user(username="avail_reviewer")
        profile = apply_for_reviewer(cls.reviewer, ["ha"])
        profile.status = ReviewerStatus.APPROVED
        profile.save()

    def languages(self):
        return {s["slug"]: s["languages"] for s in self.client.get("/api/v1/tafsir/sources").json()}

    def passages(self, slug="saadi", **params):
        return self.client.get(f"/api/v1/tafsir/sources/{slug}/surahs/1/entries", params).json()

    def test_nothing_released_means_no_languages(self):
        self.assertEqual(self.languages(), {"kathir": [], "saadi": []})
        self.assertEqual(self.client.get("/api/v1/tafsir/sources/saadi").json()["languages"], [])

    def test_released_or_approved_tafsir_lists_the_language(self):
        TranslationRelease.objects.create(source=self.sources["saadi"], language="ha", released=True)
        TranslationRevision.objects.filter(translation_id=self.ids["kathir", 1]).update(status="approved")
        self.assertEqual(self.languages(), {"kathir": ["ha"], "saadi": ["ha"]})

    def test_reviewer_sees_their_language_before_release(self):
        self.client.force_login(self.reviewer)
        self.assertEqual(self.languages(), {"kathir": ["ha"], "saadi": ["ha"]})

    def test_passages_say_whether_they_are_available(self):
        self.assertEqual([p["available"] for p in self.passages()], [None, None, None])
        self.assertEqual([p["available"] for p in self.passages(language="ha")], [False, False, False])

        TranslationRevision.objects.filter(translation_id=self.ids["saadi", 2]).update(status="approved")
        got = [(p["group_key"], p["available"], p["blank"]) for p in self.passages(language="ha")]
        self.assertEqual(got, [("1:1", False, False), ("1:2", True, False), ("1:3", False, True)])

    def test_available_counts_per_surah(self):
        url = "/api/v1/tafsir/sources/saadi/available-counts"
        self.assertEqual(self.client.get(url, {"language": "ha"}).json(), {})
        TranslationRelease.objects.create(source=self.sources["saadi"], language="ha", released=True)
        self.assertEqual(self.client.get(url, {"language": "ha"}).json(), {"1": 2})
        self.assertEqual(self.client.get(url, {"language": "en"}).json(), {})
        # the other tafsir is unaffected
        self.assertEqual(self.client.get("/api/v1/tafsir/sources/kathir/available-counts", {"language": "ha"}).json(), {})
