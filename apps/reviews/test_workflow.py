"""Tests the volunteer and maintainer verification workflow, including
issue reporting, amendment proposals, report resolution, role restrictions
and public translation status transitions.
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import TestCase

from apps.accounts.models import ReviewerStatus
from apps.accounts.services import apply_for_reviewer

from apps.tafsir.models import TafsirSource, TafsirEntry
from apps.tafsir.services import (
    SegmentInput,
    register_segments,
)

from verification.errors import Conflict

from .models import TranslationRevision, ReviewerReport
from .services import get_verification_service

from .workflow import (
    submit_report,
    maintainer_decision,
    resolve_report,
)

from .publication import get_public_translation


class ReviewWorkflowTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        User = get_user_model()

        cls.reader = User.objects.create_user(
            username="reader"
        )

        cls.reviewer = User.objects.create_user(
            username="volunteer"
        )

        cls.maintainer = User.objects.create_user(
            username="maintainer"
        )

        for user in (cls.reviewer, cls.maintainer):

            profile = apply_for_reviewer(
                user, ["en"]
            )

            profile.status = ReviewerStatus.APPROVED
            profile.save()

        cls.maintainer.reviewer_profile.languages.update(
            can_decide=True
        )

        source = TafsirSource.objects.create(
            slug="workflow-test",
            name="Workflow test",
        )

        TafsirEntry.objects.create(
            source=source,
            group_key="1:1",
            source_arabic="نص تجريبي",
        )

        segment = register_segments(
            tafsir_source=source.slug,
            group_key="1:1",
            segments=[
                SegmentInput("نص تجريبي")
            ],
        )[0]

        translation = get_verification_service().register({
            "segment_id": segment.segment_id,
            "source_arabic": segment.source_arabic,
            "language": "en",
            "translation": "Original translation.",
        })

        cls.translation_id = translation.id

    def report(self, kind="issue", new_text=None):

        return submit_report(
            translation_id=self.translation_id,
            version=1,
            reviewer=self.reviewer,
            kind=kind,
            description="Volunteer assessment.",
            new_text=new_text,
        )

    def decide(self, version, decision):

        return maintainer_decision(
            translation_id=self.translation_id,
            version=version,
            maintainer=self.maintainer,
            decision=decision,
            comment="Maintainer assessment.",
        )

    def public(self):

        return get_public_translation(
            self.translation_id
        )

    def test_initial_translation_visible(self):

        result = self.public()

        self.assertEqual(
            result["verification_status"],
            "unverified",
        )

        self.assertFalse(result["verified"])

        self.assertEqual(
            result["text"],
            "Original translation.",
        )

    def test_reader_cannot_report(self):

        with self.assertRaises(PermissionDenied):

            submit_report(
                translation_id=self.translation_id,
                version=1,
                reviewer=self.reader,
                kind="issue",
                description="Example issue.",
            )

    def test_volunteer_cannot_verify(self):

        with self.assertRaises(PermissionDenied):

            maintainer_decision(
                translation_id=self.translation_id,
                version=1,
                maintainer=self.reviewer,
                decision="approved",
                comment="Unauthorised approval.",
            )

    def test_recommendation(self):

        report = self.report(
            kind="recommendation"
        )

        self.assertEqual(
            self.public()["verification_status"],
            "under_review",
        )

        self.decide(1, "approved")

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            "resolved",
        )

        self.assertTrue(
            self.public()["verified"]
        )

    def test_issue_without_amendment(self):

        self.report()

        self.assertEqual(
            TranslationRevision.objects.count(),
            1,
        )

        self.assertEqual(
            self.public()["verification_status"],
            "issues_identified",
        )

        with self.assertRaises(Conflict):

            self.decide(1, "approved")

    def test_accept_amendment(self):

        report = self.report(
            new_text="Corrected translation."
        )

        self.assertEqual(
            report.proposed_revision.version,
            2,
        )

        self.assertEqual(
            self.public()["version"],
            1,
        )

        self.decide(2, "approved")

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            "resolved",
        )

        self.assertEqual(
            self.public()["version"],
            2,
        )

        self.assertEqual(
            self.public()["text"],
            "Corrected translation.",
        )

        self.assertTrue(
            self.public()["verified"]
        )

    def test_dispute_amendment(self):

        report = self.report(
            new_text="Unsuitable correction."
        )

        self.decide(2, "rejected")

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            "open",
        )

        self.assertEqual(
            self.public()["version"],
            1,
        )

        self.assertEqual(
            self.public()["verification_status"],
            "issues_identified",
        )

    def test_dismiss_issue(self):

        report = self.report()

        resolve_report(
            translation_id=self.translation_id,
            report_id=report.pk,
            maintainer=self.maintainer,
            outcome="dismissed",
            comment="The original wording is accurate.",
        )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            "dismissed",
        )

        self.decide(1, "approved")

        self.assertTrue(
            self.public()["verified"]
        )

    def test_verified_translation_receives_issue(self):

        self.decide(1, "approved")

        self.report()

        result = self.public()

        self.assertTrue(result["verified"])
        self.assertTrue(result["has_open_issues"])

        self.assertEqual(
            result["verification_status"],
            "issues_identified",
        )

    def test_rejected_initial_translation_visible(self):

        self.decide(1, "rejected")

        result = self.public()

        self.assertFalse(result["verified"])

        self.assertEqual(
            result["verification_status"],
            "issues_identified",
        )