"""End-to-end HTTP integration tests for the translation review API.

Verifies public access, authenticated review operations, language-specific
permissions, maintainer decisions, revision comparison and CSRF protection.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase, Client

from apps.accounts.models import ReviewerStatus
from apps.accounts.services import apply_for_reviewer

from apps.tafsir.models import (
    TafsirSource,
    TafsirEntry,
)

from apps.tafsir.services import (
    SegmentInput,
    register_segments,
)

from .models import TranslationRelease
from .services import get_verification_service


class ReviewAPITests(TestCase):

    @classmethod
    def setUpTestData(cls):

        User = get_user_model()

        cls.reader = User.objects.create_user(
            username="api_reader"
        )

        cls.reviewer = User.objects.create_user(
            username="api_reviewer"
        )

        cls.maintainer = User.objects.create_user(
            username="api_maintainer"
        )

        for user in (cls.reviewer, cls.maintainer):

            profile = apply_for_reviewer(
                user,
                ["en"],
            )

            profile.status = ReviewerStatus.APPROVED
            profile.save()

        cls.maintainer.reviewer_profile.languages.update(
            can_decide=True
        )

        source = TafsirSource.objects.create(
            slug="api-test",
            name="API integration test",
        )

        cls.entry = TafsirEntry.objects.create(
            source=source,
            group_key="1:1",
            source_arabic="نص تجريبي",
        )

        cls.segment = register_segments(
            tafsir_source=source.slug,
            group_key=cls.entry.group_key,
            segments=[
                SegmentInput(cls.entry.source_arabic)
            ],
        )[0]

        service = get_verification_service()

        cls.translation = service.register({
            "segment_id": cls.segment.segment_id,
            "source_arabic": cls.segment.source_arabic,
            "language": "en",
            "translation": "Original translation.",
            "overall_risk": "high",
        })

        cls.hindi_translation = service.register({
            "segment_id": cls.segment.segment_id,
            "source_arabic": cls.segment.source_arabic,
            "language": "hi",
            "translation": "उदाहरण अनुवाद।",
        })

    def setUp(self):

        self.review_url = (
            "/api/v1/reviews/translations/"
            f"{self.translation.id}"
        )

        self.public_url = (
            "/api/v1/translations/"
            f"{self.translation.id}"
        )

    def submit(self, user, **kwargs):

        self.client.force_login(user)

        payload = {
            "version": 1,
            "kind": "issue",
            "description": "Incorrect wording.",
            **kwargs,
        }

        return self.client.post(
            self.review_url + "/report",
            payload,
            content_type="application/json",
        )

    def decide(self, user, version, action):

        self.client.force_login(user)

        return self.client.post(
            self.review_url + f"/{action}",
            {
                "version": version,
                "comment": "Maintainer assessment.",
            },
            content_type="application/json",
        )

    def release(self):
        # readers only see released (or approved) passages
        TranslationRelease.objects.create(
            source=self.entry.source, language="en", released=True,
        )

    def test_public_translation_available(self):

        self.release()
        response = self.client.get(self.public_url)

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertFalse(data["verified"])

        self.assertEqual(
            data["verification_status"],
            "unverified",
        )

        self.assertNotIn("qa_report", data)

    def test_translations_by_entry(self):

        self.release()
        response = self.client.get(
            f"/api/v1/translations/by-entry/{self.entry.pk}",
            {"language": "en"},
        )

        self.assertEqual(response.status_code, 200)

        items = response.json()["items"]

        self.assertEqual(len(items), 1)

        self.assertEqual(
            items[0]["segment_id"],
            self.segment.segment_id,
        )

    def test_anonymous_review_access_denied(self):

        response = self.client.get(
            "/api/v1/reviews/pending"
        )

        self.assertEqual(response.status_code, 401)

    def test_reader_cannot_submit_report(self):

        response = self.submit(self.reader)

        self.assertEqual(response.status_code, 403)

    def test_reviewer_language_scope(self):

        self.client.force_login(self.reviewer)

        response = self.client.get(
            "/api/v1/reviews/pending"
        )

        self.assertEqual(response.status_code, 200)

        items = response.json()["items"]

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["language"], "en")

        response = self.client.get(
            "/api/v1/reviews/translations/"
            f"{self.hindi_translation.id}"
        )

        self.assertEqual(response.status_code, 403)

    def test_volunteer_cannot_approve(self):

        response = self.decide(
            self.reviewer,
            1,
            "approve",
        )

        self.assertEqual(response.status_code, 403)

    def test_verification_recommendation(self):

        response = self.submit(
            self.reviewer,
            kind="recommendation",
            description="Translation appears accurate.",
        )

        self.assertEqual(response.status_code, 201)

        public = self.client.get(
            self.public_url
        ).json()

        self.assertEqual(
            public["verification_status"],
            "under_review",
        )

        response = self.decide(
            self.maintainer,
            1,
            "approve",
        )

        self.assertEqual(response.status_code, 200)

        public = self.client.get(
            self.public_url
        ).json()

        self.assertTrue(public["verified"])

    def test_amendment_and_approval(self):

        response = self.submit(
            self.reviewer,
            new_text="Corrected translation.",
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(
            response.json()["proposed_version"],
            2,
        )

        public = self.client.get(
            self.public_url
        ).json()

        self.assertEqual(public["version"], 1)

        self.assertTrue(
            public["has_pending_amendment"]
        )

        response = self.decide(
            self.maintainer,
            2,
            "approve",
        )

        self.assertEqual(response.status_code, 200)

        public = self.client.get(
            self.public_url
        ).json()

        self.assertEqual(public["version"], 2)
        self.assertTrue(public["verified"])

        self.assertEqual(
            public["text"],
            "Corrected translation.",
        )

    def test_disputed_amendment_remains_private(self):

        response = self.submit(
            self.reviewer,
            new_text="Unsuitable correction.",
        )

        report_id = response.json()["id"]

        response = self.decide(
            self.maintainer,
            2,
            "reject",
        )

        self.assertEqual(response.status_code, 200)

        public = self.client.get(
            self.public_url
        ).json()

        self.assertEqual(public["version"], 1)

        self.assertTrue(
            public["has_open_issues"]
        )

        reports = self.client.get(
            self.review_url + "/reports"
        ).json()["items"]

        report = next(
            item for item in reports
            if item["id"] == report_id
        )

        self.assertEqual(report["status"], "open")

    def test_stale_amendment_conflict(self):

        response = self.submit(
            self.reviewer,
            new_text="First correction.",
        )

        self.assertEqual(response.status_code, 201)

        response = self.submit(
            self.reviewer,
            new_text="Conflicting correction.",
        )

        self.assertEqual(response.status_code, 409)

    def test_history_and_comparison(self):

        response = self.submit(
            self.reviewer,
            new_text="Corrected translation.",
        )

        self.assertEqual(response.status_code, 201)

        history = self.client.get(
            self.review_url + "/history"
        )

        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.json()), 2)

        comparison = self.client.get(
            self.review_url + "/compare",
            {
                "old_version": 1,
                "new_version": 2,
            },
        )

        self.assertEqual(comparison.status_code, 200)

        self.assertTrue(any(
            change["operation"] != "equal"
            for change in comparison.json()
        ))

    def test_maintainer_report_resolution(self):

        response = self.submit(self.reviewer)

        report_id = response.json()["id"]

        response = self.decide(
            self.maintainer,
            1,
            "approve",
        )

        self.assertEqual(response.status_code, 409)

        response = self.client.post(
            self.review_url
            + f"/reports/{report_id}/resolve",
            {
                "outcome": "dismissed",
                "comment": "The source supports the wording.",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["status"],
            "dismissed",
        )

        response = self.decide(
            self.maintainer,
            1,
            "approve",
        )

        self.assertEqual(response.status_code, 200)

    def test_maintainer_reports_queue_permissions(self):

        response = self.submit(self.reviewer)

        self.assertEqual(response.status_code, 201)

        response = self.client.get(
            "/api/v1/reviews/reports"
        )

        self.assertEqual(response.status_code, 403)

        self.client.force_login(self.maintainer)

        response = self.client.get(
            "/api/v1/reviews/reports"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            len(response.json()["items"]),
            1,
        )

    def test_account_role(self):

        self.client.force_login(self.maintainer)

        response = self.client.get(
            "/api/v1/accounts/me"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["role"],
            "maintainer",
        )

    def test_csrf_protection(self):

        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(self.reviewer)

        payload = {
            "version": 1,
            "kind": "issue",
            "description": "Example concern.",
        }

        response = client.post(
            self.review_url + "/report",
            payload,
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)

        token_response = client.get(
            "/api/v1/accounts/csrf"
        )

        self.assertEqual(
            token_response.status_code,
            200,
        )

        token = token_response.json()["csrf_token"]

        response = client.post(
            self.review_url + "/report",
            payload,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(response.status_code, 201)