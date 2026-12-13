"""Readers only see passages a maintainer released (the whole tafsir in that
language) or approved. Reviewers still see everything in their languages.
Maintainers release and withdraw from the API and the admin."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import ReviewerStatus
from apps.accounts.services import apply_for_reviewer
from apps.content.models import Language
from apps.tafsir.models import TafsirEntry, TafsirSource
from apps.tafsir.services import SegmentInput, register_segments

from .models import TranslationRelease, TranslationRevision
from .services import get_verification_service


def approve(translation_id):
    TranslationRevision.objects.filter(
        translation_id=translation_id
    ).update(status="approved")


class ReleaseTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        User = get_user_model()
        cls.reader = User.objects.create_user(username="rel_reader")
        cls.reviewer = User.objects.create_user(username="rel_reviewer")
        cls.maintainer = User.objects.create_user(username="rel_maintainer")
        cls.other_maintainer = User.objects.create_user(username="rel_other")

        for user, langs in (
            (cls.reviewer, ["en"]),
            (cls.maintainer, ["en"]),
            (cls.other_maintainer, ["ha"]),
        ):
            profile = apply_for_reviewer(user, langs)
            profile.status = ReviewerStatus.APPROVED
            profile.save()
        for user in (cls.maintainer, cls.other_maintainer):
            user.reviewer_profile.languages.update(can_decide=True)

        service = get_verification_service()
        cls.sources, cls.entries, cls.ids = {}, {}, {}
        for slug in ("saadi", "kathir"):
            source = TafsirSource.objects.create(slug=slug, name=slug.title())
            entry = TafsirEntry.objects.create(
                source=source, group_key="1:1", source_arabic="نص"
            )
            segment = register_segments(
                tafsir_source=slug, group_key="1:1",
                segments=[SegmentInput("نص")],
            )[0]
            cls.sources[slug], cls.entries[slug] = source, entry
            for lang in ("en", "ha"):
                cls.ids[slug, lang] = service.register({
                    "segment_id": segment.segment_id,
                    "source_arabic": "نص",
                    "language": lang,
                    "translation": f"{slug} in {lang}",
                    "overall_risk": "low",
                }).id

    def by_entry(self, slug="saadi", lang="en"):
        response = self.client.get(
            f"/api/v1/translations/by-entry/{self.entries[slug].pk}",
            {"language": lang},
        )
        self.assertEqual(response.status_code, 200)
        return response.json()["items"]

    def one(self, slug="saadi", lang="en"):
        return self.client.get(f"/api/v1/translations/{self.ids[slug, lang]}")

    def release(self, slug="saadi", lang="en", released=True):
        TranslationRelease.objects.update_or_create(
            source=self.sources[slug], language=lang,
            defaults={"released": released},
        )

    def post_release(self, user, released=True, slug="saadi", lang="en"):
        self.client.force_login(user)
        return self.client.post(
            "/api/v1/reviews/releases",
            {"source": slug, "language": lang, "released": released},
            content_type="application/json",
        )

    # what readers see

    def test_unreleased_translation_is_hidden_from_readers(self):
        self.assertEqual(self.by_entry(), [])
        self.assertEqual(self.one().status_code, 404)

        self.client.force_login(self.reader)
        self.assertEqual(self.by_entry(), [])
        self.assertEqual(self.one().status_code, 404)

    def test_released_translation_is_public_but_not_reviewed(self):
        self.release()
        items = self.by_entry()
        self.assertEqual([i["text"] for i in items], ["saadi in en"])
        self.assertTrue(items[0]["public"])
        self.assertFalse(items[0]["verified"])
        self.assertEqual(items[0]["verification_status"], "unverified")
        self.assertEqual(self.one().status_code, 200)

    def test_withdrawn_translation_is_hidden_again(self):
        self.release()
        self.release(released=False)
        self.assertEqual(self.by_entry(), [])
        self.assertEqual(self.one().status_code, 404)

    def test_approved_passage_is_public_without_a_release(self):
        approve(self.ids["saadi", "en"])
        items = self.by_entry()
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["verified"])
        self.assertEqual(self.one().status_code, 200)

    def test_release_covers_only_its_tafsir_and_language(self):
        self.release("saadi", "en")
        self.assertEqual(len(self.by_entry("saadi", "en")), 1)
        self.assertEqual(self.by_entry("saadi", "ha"), [])
        self.assertEqual(self.by_entry("kathir", "en"), [])

    # what reviewers see

    def test_reviewer_sees_hidden_passages_in_their_language(self):
        self.client.force_login(self.reviewer)
        items = self.by_entry()
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0]["public"])
        self.assertEqual(self.one().status_code, 200)
        self.assertFalse(self.one().json()["public"])

    def test_reviewer_does_not_see_hidden_passages_in_other_languages(self):
        self.client.force_login(self.reviewer)
        self.assertEqual(self.by_entry(lang="ha"), [])
        self.assertEqual(self.one(lang="ha").status_code, 404)

    # language list

    def test_language_counts_only_readable_entries(self):
        Language.objects.update_or_create(code="en", defaults={"name": "English", "is_active": True})
        Language.objects.update_or_create(code="ha", defaults={"name": "Hausa", "is_active": True})

        def counts():
            return {
                l["code"]: l["translated_entries"]
                for l in self.client.get("/api/v1/languages").json()
            }

        self.assertEqual((counts()["en"], counts()["ha"]), (0, 0))
        self.release("saadi", "en")
        approve(self.ids["kathir", "ha"])
        self.assertEqual((counts()["en"], counts()["ha"]), (1, 1))

    # releasing

    def test_maintainer_releases_and_withdraws(self):
        response = self.post_release(self.maintainer)
        self.assertEqual(response.status_code, 200)
        row = response.json()
        self.assertTrue(row["released"])
        self.assertEqual((row["source"], row["language"], row["passages"]), ("saadi", "en", 1))
        self.assertEqual(row["changed_by"], "rel_maintainer")
        self.client.logout()
        self.assertEqual(len(self.by_entry()), 1)

        self.assertFalse(self.post_release(self.maintainer, released=False).json()["released"])
        self.client.logout()
        self.assertEqual(self.by_entry(), [])
        self.assertEqual(TranslationRelease.objects.count(), 1)

    def test_only_maintainers_of_that_language_can_release(self):
        self.assertEqual(self.post_release(self.reviewer).status_code, 403)
        self.assertEqual(self.post_release(self.other_maintainer).status_code, 403)
        self.assertEqual(self.post_release(self.reader).status_code, 403)
        self.client.logout()
        response = self.client.post(
            "/api/v1/reviews/releases",
            {"source": "saadi", "language": "en", "released": True},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertFalse(TranslationRelease.objects.exists())

    def test_unknown_tafsir_is_404(self):
        self.assertEqual(self.post_release(self.maintainer, slug="nope").status_code, 404)

    def test_release_list_shows_the_maintainers_languages_with_progress(self):
        approve(self.ids["kathir", "en"])
        self.release("saadi", "en")
        self.client.force_login(self.maintainer)
        rows = self.client.get("/api/v1/reviews/releases").json()
        self.assertEqual(
            [(r["source"], r["language"], r["passages"], r["approved"], r["released"]) for r in rows],
            [("kathir", "en", 1, 1, False), ("saadi", "en", 1, 0, True)],
        )

        self.client.force_login(self.reviewer)
        self.assertEqual(self.client.get("/api/v1/reviews/releases").json(), [])

    def test_admin_actions_release_and_withdraw(self):
        admin = get_user_model().objects.create_superuser("rel_admin", password="x")
        row = TranslationRelease.objects.create(source=self.sources["saadi"], language="en")
        self.client.force_login(admin)
        url = "/admin/reviews/translationrelease/"

        self.client.post(url, {"action": "release", "_selected_action": [row.pk]})
        row.refresh_from_db()
        self.assertTrue(row.released)
        self.assertEqual(row.changed_by, admin)

        self.client.post(url, {"action": "withdraw", "_selected_action": [row.pk]})
        row.refresh_from_db()
        self.assertFalse(row.released)
