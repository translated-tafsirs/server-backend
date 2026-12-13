"""Any signed-in reader can suggest a fix with new wording on a passage they
can see. It goes into the review queue like a reviewer's fix. Readers have
no review queue; they follow their suggestions in My suggestions."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import ReviewerStatus
from apps.accounts.services import apply_for_reviewer
from apps.tafsir.models import TafsirEntry, TafsirSource
from apps.tafsir.services import SegmentInput, register_segments

from . import workflow
from .models import ReviewerReport, TranslationRelease, TranslationRevision
from .services import get_verification_service


class ReaderSuggestionTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.reader = User.objects.create_user(username="sugg_reader")
        cls.other_reader = User.objects.create_user(username="sugg_other")
        cls.reviewer = User.objects.create_user(username="sugg_reviewer")
        cls.maintainer = User.objects.create_user(username="sugg_maintainer")
        for user in (cls.reviewer, cls.maintainer):
            profile = apply_for_reviewer(user, ["ha"])
            profile.status = ReviewerStatus.APPROVED
            profile.save()
        cls.maintainer.reviewer_profile.languages.update(can_decide=True)

        cls.source = TafsirSource.objects.create(slug="sugg", name="Sugg Tafsir")
        TafsirEntry.objects.create(source=cls.source, group_key="1:1", source_arabic="نص")
        segment = register_segments(tafsir_source="sugg", group_key="1:1", segments=[SegmentInput("نص")])[0]
        cls.tid = get_verification_service().register({
            "segment_id": segment.segment_id, "source_arabic": "نص", "language": "ha",
            "translation": "Original wording.", "overall_risk": "low",
        }).id

    def setUp(self):
        TranslationRelease.objects.create(source=self.source, language="ha", released=True)

    def suggest(self, user, text="Better wording.", version=1, kind="issue", **extra):
        self.client.force_login(user)
        payload = {"version": version, "kind": kind, "description": "Grammar."}
        if text is not None:
            payload["new_text"] = text
        payload.update(extra)
        return self.client.post(
            f"/api/v1/reviews/translations/{self.tid}/report", payload,
            content_type="application/json",
        )

    def mine(self, user):
        self.client.force_login(user)
        return self.client.get("/api/v1/reviews/my-suggestions").json()

    def decide(self, action, version=2):
        self.client.force_login(self.maintainer)
        return self.client.post(
            f"/api/v1/reviews/translations/{self.tid}/{action}",
            {"version": version, "comment": "Thanks."}, content_type="application/json",
        )

    def test_reader_fix_goes_into_the_review_queue(self):
        response = self.suggest(self.reader)
        self.assertEqual(response.status_code, 201)
        revision = TranslationRevision.objects.get(translation_id=self.tid, version=2)
        self.assertEqual((revision.status, revision.text, revision.author), ("pending", "Better wording.", self.reader))

        self.client.force_login(self.reviewer)
        queue = self.client.get("/api/v1/reviews/pending", {"view": "changes"}).json()["items"]
        self.assertEqual([(q["id"], q["latest_version"]) for q in queue], [(str(self.tid), 2)])

    def test_reader_has_no_review_queue(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get("/api/v1/reviews/pending").status_code, 403)

    def test_signed_out_cannot_suggest(self):
        response = self.client.post(
            f"/api/v1/reviews/translations/{self.tid}/report",
            {"version": 1, "kind": "issue", "description": "x", "new_text": "y"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_reader_cannot_suggest_on_a_hidden_passage(self):
        TranslationRelease.objects.update(released=False)
        self.assertEqual(self.suggest(self.reader).status_code, 404)
        self.assertFalse(ReviewerReport.objects.exists())

    def test_reader_can_only_suggest_new_wording(self):
        self.assertEqual(self.suggest(self.reader, kind="recommendation", text=None).status_code, 403)
        self.assertEqual(self.suggest(self.reader, text=None).status_code, 403)
        self.assertFalse(ReviewerReport.objects.exists())

    def test_reader_waits_while_a_fix_is_pending(self):
        self.assertEqual(self.suggest(self.reviewer, text="Reviewer wording.").status_code, 201)
        response = self.suggest(self.reader)
        self.assertEqual(response.status_code, 409)
        self.assertIn("already waiting for review", response.json()["detail"])
        # the public page tells the reader too
        self.client.logout()
        self.assertTrue(self.client.get(f"/api/v1/translations/{self.tid}").json()["has_pending_amendment"])

    def test_reader_builds_on_a_sent_back_version(self):
        self.suggest(self.reviewer, text="Reviewer wording.")
        self.assertEqual(self.decide("reject").status_code, 200)
        # readers still see version 1, and send version 1
        self.assertEqual(self.suggest(self.reader).status_code, 201)
        self.assertEqual(
            TranslationRevision.objects.get(translation_id=self.tid, version=3).text,
            "Better wording.",
        )

    def test_daily_limit_for_readers(self):
        reports = [
            ReviewerReport(revision=TranslationRevision.objects.get(translation_id=self.tid, version=1),
                           reviewer=self.reader, kind="issue", description="old")
            for _ in range(workflow.READER_SUGGESTIONS_PER_DAY)
        ]
        ReviewerReport.objects.bulk_create(reports)
        response = self.suggest(self.reader)
        self.assertEqual(response.status_code, 409)
        self.assertIn("try again tomorrow", response.json()["detail"])

    def test_my_suggestions_follow_the_review(self):
        self.suggest(self.reader)
        [s] = self.mine(self.reader)
        self.assertEqual((s["text"], s["state"], s["language"], s["source_name"]), ("Better wording.", "waiting", "ha", "Sugg Tafsir"))
        self.assertEqual(self.mine(self.other_reader), [])

        self.decide("approve")
        [s] = self.mine(self.reader)
        self.assertEqual((s["state"], s["comment"]), ("approved", "Thanks."))

    def test_sent_back_and_dismissed_suggestions(self):
        self.suggest(self.reader)
        self.decide("reject")
        self.assertEqual(self.mine(self.reader)[0]["state"], "sent_back")

        report = ReviewerReport.objects.get()
        self.client.force_login(self.maintainer)
        self.client.post(
            f"/api/v1/reviews/translations/{self.tid}/reports/{report.pk}/resolve",
            {"outcome": "dismissed", "comment": "Not needed."}, content_type="application/json",
        )
        # a sent-back fix stays "sent back" even once its report is closed
        self.assertEqual(self.mine(self.reader)[0]["state"], "sent_back")

    def test_my_suggestions_needs_sign_in(self):
        self.assertEqual(self.client.get("/api/v1/reviews/my-suggestions").status_code, 401)

    def test_maintainer_can_do_reviewer_actions(self):
        # recommend, dispute and propose a fix, as a reviewer would
        self.assertEqual(self.suggest(self.maintainer, kind="recommendation", text=None).status_code, 201)
        self.assertEqual(self.suggest(self.maintainer, text=None).status_code, 201)
        self.assertEqual(self.suggest(self.maintainer, text="Maintainer wording.").status_code, 201)
        self.client.force_login(self.maintainer)
        self.assertEqual(self.client.get("/api/v1/reviews/pending").status_code, 200)
