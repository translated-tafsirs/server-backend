"""Tests local Quran ID account provisioning, reviewer onboarding,
language-specific authorisation and authenticated account API access.

Live OAuth token exchange and cryptographic callback validation require
separate provider integration testing.
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import TestCase, override_settings

from verification.errors import Conflict, InvalidInput

from apps.reviews.permissions import (
    can_review,
    can_decide,
    require_decision_permission,
)

from .authentication import get_or_create_quran_user

from .models import (
    ReviewerProfile,
    ReviewerStatus,
)

from .services import apply_for_reviewer


class ReviewerTests(TestCase):

    def setUp(self):

        self.user = get_user_model().objects.create_user(
            username="test_reviewer"
        )

    def apply(self):

        return apply_for_reviewer(
            self.user,
            ["EN", "hi"],
        )

    def test_reader_has_no_permissions(self):

        self.assertFalse(
            can_review(self.user, "en")
        )

        self.assertFalse(
            can_decide(self.user, "en")
        )

    def test_pending_application(self):

        profile = self.apply()

        self.assertEqual(
            profile.status,
            ReviewerStatus.PENDING,
        )

        self.assertFalse(
            can_review(self.user, "en")
        )

    def test_duplicate_application(self):

        self.apply()

        with self.assertRaises(Conflict):

            self.apply()

    def test_invalid_language(self):

        with self.assertRaises(InvalidInput):

            apply_for_reviewer(
                self.user,
                ["invalid_language"],
            )

        self.assertEqual(
            ReviewerProfile.objects.count(),
            0,
        )

    def test_language_permissions(self):

        profile = self.apply()

        profile.status = ReviewerStatus.APPROVED

        profile.save()

        self.assertTrue(
            can_review(self.user, "en")
        )

        self.assertTrue(
            can_review(self.user, "hi")
        )

        self.assertFalse(
            can_review(self.user, "ur")
        )

        self.assertFalse(
            can_decide(self.user, "en")
        )

    def test_senior_reviewer(self):

        profile = self.apply()

        profile.status = ReviewerStatus.APPROVED

        profile.save()

        profile.languages.filter(
            language="en"
        ).update(can_decide=True)

        self.assertTrue(
            can_decide(self.user, "en")
        )

        self.assertFalse(
            can_decide(self.user, "hi")
        )

        with self.assertRaises(PermissionDenied):

            require_decision_permission(
                self.user,
                "hi",
            )

    def test_suspension_revokes_permissions(self):

        profile = self.apply()

        profile.status = ReviewerStatus.APPROVED

        profile.save()

        self.assertTrue(
            can_review(self.user, "en")
        )

        profile.status = ReviewerStatus.SUSPENDED

        profile.save()

        self.assertFalse(
            can_review(self.user, "en")
        )

    def test_unauthenticated_api_request(self):

        response = self.client.get(
            "/api/v1/accounts/me"
        )

        self.assertEqual(
            response.status_code, 401
        )

    def test_authenticated_api_request(self):

        self.client.force_login(self.user)

        response = self.client.get(
            "/api/v1/accounts/me"
        )

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.json()["id"],
            self.user.pk,
        )

    def test_apply_through_api(self):

        self.client.force_login(self.user)

        response = self.client.post(
            "/api/v1/accounts/reviewer/apply",

            {"languages": ["en", "hi"]},

            content_type="application/json",
        )

        self.assertEqual(
            response.status_code, 200
        )

        self.assertEqual(
            response.json()["reviewer_status"],
            "pending",
        )


@override_settings(
    QURAN_ID_ISSUER=(
        "https://prelive-oauth2.quran.foundation"
    )
)
class QuranIdentityTests(TestCase):

    issuer = "https://prelive-oauth2.quran.foundation"

    def test_identity_created(self):

        user = get_or_create_quran_user(
            issuer=self.issuer,
            subject="example-subject",
        )

        self.assertFalse(
            user.has_usable_password()
        )

        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_identity_reused(self):

        first = get_or_create_quran_user(
            issuer=self.issuer,
            subject="example-subject",
        )

        second = get_or_create_quran_user(
            issuer=self.issuer,
            subject="example-subject",
        )

        self.assertEqual(
            first.pk,
            second.pk,
        )

    def test_incorrect_issuer(self):

        with self.assertRaises(InvalidInput):

            get_or_create_quran_user(
                issuer="https://invalid.example",
                subject="example-subject",
            )

    def test_inactive_account_denied(self):

        user = get_or_create_quran_user(
            issuer=self.issuer,
            subject="example-subject",
        )

        user.is_active = False

        user.save()

        with self.assertRaises(PermissionDenied):

            get_or_create_quran_user(
                issuer=self.issuer,
                subject="example-subject",
            )