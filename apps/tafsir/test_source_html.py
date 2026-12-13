"""The scholar's original QUL HTML is sent with the Arabic, so pages can show
its paragraphs, headings, Quran quotes and [[footnotes]].
"""

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import ReviewerStatus
from apps.accounts.services import apply_for_reviewer
from apps.quran.models import Ayah, Surah
from apps.reviews.models import TranslationRelease
from apps.reviews.services import get_verification_service
from apps.tafsir.models import (
    TafsirEntry,
    TafsirEntryAyah,
    TafsirSegment,
    TafsirSource,
)
from apps.tafsir.services import SegmentInput, register_segments


HTML = '<div class=ar lang=ar><p>قال <span class="qpc-hafs">﴿مالك﴾</span> [[حاشية]].</p><p>ثانٍ</p></div>'


class SourceHtmlTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        surah = Surah.objects.create(
            number=1, name_arabic="الفاتحة", name_english="Al-Fatihah", ayah_count=7,
        )
        ayahs = [
            Ayah.objects.create(surah=surah, number=n, arabic_text="آية")
            for n in (1, 2)
        ]
        cls.source = TafsirSource.objects.create(slug="html", name="HTML Tafsir")

        cls.entry = TafsirEntry.objects.create(
            source=cls.source, group_key="1:1",
            source_arabic="قال ﴿مالك﴾ [[حاشية]].\nثانٍ",
            metadata={"source_html": HTML},
        )
        TafsirEntryAyah.objects.create(entry=cls.entry, ayah=ayahs[0])

        cls.plain = TafsirEntry.objects.create(
            source=cls.source, group_key="1:2", source_arabic="نص",
        )
        TafsirEntryAyah.objects.create(entry=cls.plain, ayah=ayahs[1])

        segment = register_segments(
            tafsir_source=cls.source.slug,
            group_key=cls.entry.group_key,
            segments=[SegmentInput(cls.entry.source_arabic, "entry")],
        )[0]
        registered = get_verification_service().register({
            "segment_id": segment.segment_id,
            "source_arabic": segment.source_arabic,
            "language": "en",
            "translation": "He said “Master” [[a note]].",
        })
        cls.translation_id = registered.id
        # readers only see released translations
        TranslationRelease.objects.create(source=cls.source, language="en", released=True)

        cls.reviewer = get_user_model().objects.create_user(username="html_reviewer")
        profile = apply_for_reviewer(cls.reviewer, ["en"])
        profile.status = ReviewerStatus.APPROVED
        profile.save()

    def test_tafsir_entry_has_original_html(self):

        data = self.client.get(
            "/api/v1/tafsir/ayah/1/1", {"source": "html"}
        ).json()

        self.assertEqual(data[0]["source_html"], HTML)

    def test_entry_without_html_sends_empty(self):

        data = self.client.get(
            "/api/v1/tafsir/ayah/1/2", {"source": "html"}
        ).json()

        self.assertEqual(data[0]["source_html"], "")

    def test_public_translation_has_html(self):

        data = self.client.get(
            f"/api/v1/translations/{self.translation_id}"
        ).json()

        self.assertEqual(data["source_html"], HTML)

    def test_review_detail_has_html(self):

        self.client.force_login(self.reviewer)
        data = self.client.get(
            f"/api/v1/reviews/translations/{self.translation_id}"
        ).json()

        self.assertEqual(data["source_html"], HTML)

    def test_part_of_an_entry_has_no_html(self):

        # a segment covering only part of its entry must not carry the
        # whole entry's HTML
        part = TafsirSegment(
            entry=self.entry, segment_id="x", segment_order=2,
            source_arabic="ثانٍ",
        )
        self.assertEqual(part.source_html, "")
        self.assertEqual(self.entry.segments.get().source_html, HTML)
