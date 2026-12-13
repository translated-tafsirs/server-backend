"""Maintainers approve reviewer applications and remove reviewers on the site
(reviewers.html, /api/v1/accounts/reviewers): only for people sharing a language
they maintain, never themselves or another maintainer."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.reviews.permissions import can_review

from .models import ReviewerProfile, ReviewerStatus
from .services import apply_for_reviewer


def make(username, languages, status=ReviewerStatus.PENDING, decide=False):
    user = get_user_model().objects.create_user(username=username)
    profile = apply_for_reviewer(user, languages)
    profile.status = status
    profile.save()
    if decide:
        profile.languages.update(can_decide=True)
    return user


class ReviewerApprovalTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.en_maintainer = make("m_en", ["en"], ReviewerStatus.APPROVED, decide=True)
        cls.ha_maintainer = make("m_ha", ["ha"], ReviewerStatus.APPROVED, decide=True)
        cls.applicant = make("applicant", ["en", "hi"])          # asks for en and hi
        cls.ha_applicant = make("ha_applicant", ["ha"])
        cls.reviewer = make("rev_en", ["en"], ReviewerStatus.APPROVED)
        cls.reader = get_user_model().objects.create_user(username="reader")

    def url(self, user=None):
        return f"/api/v1/accounts/reviewers/{(user or self.applicant).reviewer_profile.pk}"

    def post(self, user, action, as_user=None):
        self.client.force_login(as_user or self.en_maintainer)
        return self.client.post(self.url(user), {"action": action}, content_type="application/json")

    def test_list_shows_only_the_maintainers_languages_waiting_first(self):
        self.client.force_login(self.en_maintainer)
        rows = self.client.get("/api/v1/accounts/reviewers").json()
        self.assertEqual([r["username"] for r in rows], ["applicant", "m_en", "rev_en"])
        first = rows[0]
        self.assertEqual((first["status"], first["languages"], first["actions"]),
                         ("pending", ["en", "hi"], ["approve", "decline"]))
        me = next(r for r in rows if r["username"] == "m_en")
        self.assertEqual((me["maintainer"], me["actions"]), (True, []))   # can't remove yourself
        self.assertEqual(rows[2]["actions"], ["remove"])

    def test_only_maintainers_can_list_or_decide(self):
        for user in (self.reviewer, self.reader, self.applicant):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get("/api/v1/accounts/reviewers").status_code, 403)
                self.assertEqual(self.post(self.ha_applicant, "approve", as_user=user).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get("/api/v1/accounts/reviewers").status_code, 401)

    def test_approving_gives_every_language_asked_for_and_records_who(self):
        body = self.post(self.applicant, "approve").json()
        self.assertEqual((body["status"], body["decided_by"]), ("approved", "m_en"))
        self.assertTrue(can_review(self.applicant, "en"))
        self.assertTrue(can_review(self.applicant, "hi"))
        profile = ReviewerProfile.objects.get(user=self.applicant)
        self.assertEqual(profile.decided_by, self.en_maintainer)
        self.assertIsNotNone(profile.decided_at)
        # it's someone else's role now: approving twice is refused
        self.assertEqual(self.post(self.applicant, "approve").status_code, 400)

    def test_decline_then_approve_later(self):
        self.assertEqual(self.post(self.applicant, "decline").json()["status"], "rejected")
        self.assertFalse(can_review(self.applicant, "en"))
        self.assertEqual(self.post(self.applicant, "approve").json()["status"], "approved")

    def test_other_languages_are_refused(self):
        response = self.post(self.ha_applicant, "approve")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(ReviewerProfile.objects.get(user=self.ha_applicant).status, "pending")

    def test_remove_a_reviewer_takes_access_away(self):
        self.assertEqual(self.post(self.reviewer, "remove").json()["status"], "suspended")
        self.assertFalse(can_review(self.reviewer, "en"))
        self.assertEqual(self.post(self.reviewer, "approve").json()["status"], "approved")
        self.assertTrue(can_review(self.reviewer, "en"))

    def test_cannot_remove_yourself_or_a_maintainer(self):
        self.assertEqual(self.post(self.en_maintainer, "remove").status_code, 403)
        other = make("m_en2", ["en"], ReviewerStatus.APPROVED, decide=True)
        self.assertEqual(self.post(other, "remove").status_code, 403)
        self.assertEqual(ReviewerProfile.objects.get(user=other).status, "approved")

    def test_wrong_state_or_action_is_refused(self):
        self.assertEqual(self.post(self.applicant, "remove").status_code, 400)    # not approved yet
        self.assertEqual(self.post(self.reviewer, "decline").status_code, 400)    # not an application
        self.assertEqual(self.post(self.applicant, "promote").status_code, 400)
        self.client.force_login(self.en_maintainer)
        self.assertEqual(self.client.post("/api/v1/accounts/reviewers/99999", {"action": "approve"},
                                          content_type="application/json").status_code, 404)

    def test_inactive_accounts_are_left_out(self):
        self.applicant.is_active = False
        self.applicant.save()
        self.client.force_login(self.en_maintainer)
        names = [r["username"] for r in self.client.get("/api/v1/accounts/reviewers").json()]
        self.assertNotIn("applicant", names)
        self.assertEqual(self.post(self.applicant, "approve").status_code, 404)
