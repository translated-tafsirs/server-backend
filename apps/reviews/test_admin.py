"""Tests for the Django admin: review models are visible, and translations,
tafsir entries and sources can be deleted with everything under them.
"""

from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import ReviewerProfile, ReviewerStatus
from apps.accounts.services import apply_for_reviewer
from apps.quran.models import Ayah, Surah
from apps.tafsir.models import (
    TafsirEntry,
    TafsirEntryAyah,
    TafsirSegment,
    TafsirSource,
)
from apps.tafsir.services import SegmentInput, register_segments

from .models import (
    Review,
    ReviewerReport,
    Translation,
    TranslationRevision,
)
from .services import get_verification_service
from .workflow import maintainer_decision, submit_report


def url(name, *args):
    return reverse(f"admin:{name}", args=args)


class AdminTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        User = get_user_model()

        cls.admin = User.objects.create_superuser(
            username="admin", password="x"
        )
        cls.reviewer = User.objects.create_user(username="adm_reviewer")
        cls.maintainer = User.objects.create_user(username="adm_maintainer")

        for user in (cls.reviewer, cls.maintainer):
            profile = apply_for_reviewer(user, ["en", "ha"])
            profile.status = ReviewerStatus.APPROVED
            profile.save()
        cls.maintainer.reviewer_profile.languages.update(can_decide=True)

        surah = Surah.objects.create(
            number=1, name_arabic="الفاتحة",
            name_english="Al-Fatihah", ayah_count=7,
        )
        cls.ayah = Ayah.objects.create(surah=surah, number=1, arabic_text="آية")

        cls.source = TafsirSource.objects.create(slug="adm", name="Admin Tafsir")
        cls.other_source = TafsirSource.objects.create(slug="adm2", name="Other Tafsir")

        service = get_verification_service()

        def passage(source, key):
            entry = TafsirEntry.objects.create(
                source=source, group_key=key, source_arabic="نص",
            )
            TafsirEntryAyah.objects.create(entry=entry, ayah=cls.ayah)
            segment = register_segments(
                tafsir_source=source.slug,
                group_key=key,
                segments=[SegmentInput(entry.source_arabic)],
            )[0]
            made = {}
            for language in ("en", "ha"):
                registered = service.register({
                    "segment_id": segment.segment_id,
                    "source_arabic": segment.source_arabic,
                    "language": language,
                    "translation": f"Draft in {language}.",
                })
                made[language] = Translation.objects.get(pk=registered.id)
            return entry, made

        cls.entry, cls.tr = passage(cls.source, "1:1")
        cls.other_entry, cls.other_tr = passage(cls.other_source, "1:1")

        # review history on the English translation: a fix, a report
        # and a maintainer decision
        en = cls.tr["en"].pk
        submit_report(
            translation_id=en, version=1, reviewer=cls.reviewer,
            kind="issue", description="Wrong word.", new_text="Better draft.",
        )
        submit_report(
            translation_id=en, version=2, reviewer=cls.reviewer,
            kind="issue", description="Still unclear.",
        )
        maintainer_decision(
            translation_id=en, version=2, maintainer=cls.maintainer,
            decision="rejected", comment="Not yet.",
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def translations_left(self):
        return set(
            Translation.objects.values_list("pk", flat=True)
        )

    # pages load

    def test_review_models_are_visible(self):

        index = self.client.get(url("index")).content.decode()

        for name in (
            "Translations", "Translation revisions",
            "Reviewer reports", "Maintainer decisions", "Tafsir segments",
        ):
            self.assertIn(name, index)

        for name in (
            "reviews_translation", "reviews_translationrevision",
            "reviews_reviewerreport", "reviews_review",
            "tafsir_tafsirsegment",
        ):
            response = self.client.get(url(f"{name}_changelist"))
            self.assertEqual(response.status_code, 200, name)

        en = self.tr["en"]
        response = self.client.get(url("reviews_translation_change", en.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Better draft.")

        for obj, name in (
            (ReviewerReport.objects.first(), "reviews_reviewerreport"),
            (Review.objects.first(), "reviews_review"),
            (TranslationRevision.objects.first(), "reviews_translationrevision"),
            (TafsirSegment.objects.first(), "tafsir_tafsirsegment"),
        ):
            response = self.client.get(url(f"{name}_change", obj.pk))
            self.assertEqual(response.status_code, 200, name)

    def test_translation_filters(self):

        response = self.client.get(
            url("reviews_translation_changelist"),
            {"language": "ha", "segment__entry__source__id__exact": self.source.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [t.pk for t in response.context["cl"].result_list],
            [self.tr["ha"].pk],
        )

        response = self.client.get(
            url("reviews_translation_changelist"), {"latest_status": "rejected"}
        )
        self.assertEqual(
            [t.pk for t in response.context["cl"].result_list],
            [self.tr["en"].pk],
        )

    # deleting translations

    def test_delete_confirmation_lists_everything(self):

        response = self.client.get(
            url("reviews_translation_delete", self.tr["en"].pk)
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "would require deleting the following protected")
        counts = dict(response.context["model_count"])
        self.assertEqual(counts["translations"], 1)
        self.assertEqual(counts["translation revisions"], 2)
        self.assertEqual(counts["reviewer reports"], 2)
        self.assertEqual(counts["maintainer decisions"], 1)

    def test_delete_one_translation_with_history(self):

        en = self.tr["en"]

        response = self.client.post(
            url("reviews_translation_delete", en.pk), {"post": "yes"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Translation.objects.filter(pk=en.pk).exists())
        self.assertFalse(TranslationRevision.objects.filter(translation_id=en.pk).exists())
        self.assertEqual(ReviewerReport.objects.count(), 0)
        self.assertEqual(Review.objects.count(), 0)

        # the rest stays, including the segment the translation was on
        self.assertEqual(
            self.translations_left(),
            {self.tr["ha"].pk, self.other_tr["en"].pk, self.other_tr["ha"].pk},
        )
        self.assertEqual(TafsirSegment.objects.count(), 2)

    def test_bulk_delete_by_filter(self):

        ha = Translation.objects.filter(language="ha")

        response = self.client.post(
            url("reviews_translation_changelist"),
            {
                "action": "delete_selected",
                ACTION_CHECKBOX_NAME: [str(t.pk) for t in ha],
                "post": "yes",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.translations_left(),
            {self.tr["en"].pk, self.other_tr["en"].pk},
        )

    def test_bulk_delete_confirmation_page(self):

        response = self.client.post(
            url("reviews_translation_changelist"),
            {
                "action": "delete_selected",
                ACTION_CHECKBOX_NAME: [str(t.pk) for t in Translation.objects.all()],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(dict(response.context["model_count"])["translations"], 4)
        self.assertEqual(Translation.objects.count(), 4)

    # deleting tafsir entries and sources

    def test_delete_entry_with_translations(self):

        response = self.client.post(
            url("tafsir_tafsirentry_delete", self.entry.pk), {"post": "yes"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(TafsirEntry.objects.filter(pk=self.entry.pk).exists())
        self.assertFalse(TafsirSegment.objects.filter(entry_id=self.entry.pk).exists())
        self.assertEqual(
            self.translations_left(),
            {self.other_tr["en"].pk, self.other_tr["ha"].pk},
        )
        self.assertTrue(TafsirSource.objects.filter(pk=self.source.pk).exists())
        self.assertTrue(Ayah.objects.filter(pk=self.ayah.pk).exists())

    def test_delete_source_with_everything_under_it(self):

        response = self.client.get(url("tafsir_tafsirsource_delete", self.source.pk))
        counts = dict(response.context["model_count"])
        self.assertEqual(counts["Tafsir entries"], 1)
        self.assertEqual(counts["maintainer decisions"], 1)
        self.assertEqual(counts["translations"], 2)
        self.assertEqual(counts["translations"], 2)

        response = self.client.post(
            url("tafsir_tafsirsource_delete", self.source.pk), {"post": "yes"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(TafsirSource.objects.filter(pk=self.source.pk).exists())
        self.assertEqual(TafsirEntry.objects.filter(source=self.source).count(), 0)
        self.assertEqual(
            self.translations_left(),
            {self.other_tr["en"].pk, self.other_tr["ha"].pk},
        )
        self.assertTrue(Ayah.objects.filter(pk=self.ayah.pk).exists())

    # deleting single records

    def test_delete_decision_puts_revision_back_to_pending(self):

        decision = Review.objects.get()
        revision_id = decision.revision_id

        response = self.client.post(
            url("reviews_review_delete", decision.pk), {"post": "yes"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Review.objects.count(), 0)
        self.assertEqual(
            TranslationRevision.objects.get(pk=revision_id).status, "pending"
        )

        # the translation still loads, now waiting for a decision again
        segment = self.tr["en"].segment.segment_id
        loaded = get_verification_service().get(segment, "en")
        self.assertEqual(loaded.revisions[-1].status.value, "pending")

    def test_delete_one_report(self):

        report = ReviewerReport.objects.filter(proposed_revision__isnull=True).get()

        response = self.client.post(
            url("reviews_reviewerreport_delete", report.pk), {"post": "yes"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(ReviewerReport.objects.count(), 1)
        self.assertTrue(Translation.objects.filter(pk=self.tr["en"].pk).exists())

    def test_delete_reviewer_profile(self):

        profile = self.reviewer.reviewer_profile

        response = self.client.post(
            url("accounts_reviewerprofile_delete", profile.pk), {"post": "yes"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(ReviewerProfile.objects.filter(pk=profile.pk).exists())
        self.assertTrue(get_user_model().objects.filter(pk=self.reviewer.pk).exists())

    def test_history_is_read_only(self):

        revision = TranslationRevision.objects.first()

        response = self.client.post(
            url("reviews_translationrevision_change", revision.pk),
            {"text": "Rewritten."},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.client.get(url("reviews_translationrevision_delete", revision.pk)).status_code,
            403,
        )
