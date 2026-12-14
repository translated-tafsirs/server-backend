"""Deleting one version of a translation, or a suggested fix, in the admin:
the later versions move down a number so the history stays 1, 2, 3…, and the
review pages keep working on it. Release records can be deleted too."""

from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import ReviewerStatus
from apps.accounts.services import apply_for_reviewer
from apps.tafsir.models import TafsirEntry, TafsirSource
from apps.tafsir.services import SegmentInput, register_segments

from .models import Review, ReviewerReport, Translation, TranslationRelease, TranslationRevision
from .services import get_verification_service
from .workflow import maintainer_decision, submit_report


def url(name, *args):
    return reverse(f"admin:{name}", args=args)


class VersionDeletionTests(TestCase):

    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(username="admin", password="x")
        self.reviewer = User.objects.create_user(username="v_reviewer")
        self.maintainer = User.objects.create_user(username="v_maintainer")
        for user in (self.reviewer, self.maintainer):
            profile = apply_for_reviewer(user, ["en"])
            profile.status = ReviewerStatus.APPROVED
            profile.save()
        self.maintainer.reviewer_profile.languages.update(can_decide=True)

        self.source = TafsirSource.objects.create(slug="ver", name="Versions")
        TafsirEntry.objects.create(source=self.source, group_key="1:1", source_arabic="نص")
        segment = register_segments(tafsir_source="ver", group_key="1:1", segments=[SegmentInput("نص")])[0]
        self.service = get_verification_service()
        self.segment = segment.segment_id
        self.tr = self.service.register({
            "segment_id": segment.segment_id, "source_arabic": "نص",
            "language": "en", "translation": "Draft one.",
        }).id

        # v1 -> v2 (fix A); a plain issue C on v2; v2 sent back; v2 -> v3 (fix B); v3 -> v4 (fix D)
        self.fix(1, "Fix A", "Text two.")
        self.report(2, "Issue C")
        maintainer_decision(translation_id=self.tr, version=2, maintainer=self.maintainer,
                            decision="rejected", comment="Not yet.")
        self.fix(2, "Fix B", "Text three.")
        self.fix(3, "Fix D", "Text four.")
        self.client.force_login(self.admin)

    def fix(self, version, description, text):
        submit_report(translation_id=self.tr, version=version, reviewer=self.reviewer,
                      kind="issue", description=description, new_text=text)

    def report(self, version, description):
        submit_report(translation_id=self.tr, version=version, reviewer=self.reviewer,
                      kind="issue", description=description)

    def version(self, n):
        return TranslationRevision.objects.get(translation_id=self.tr, version=n)

    def history(self):
        """(version, text) as the review pages load it (this checks the history is valid)."""
        loaded = self.service.get(self.segment, "en")
        return [(r.version, r.text) for r in loaded.revisions]

    def test_delete_a_middle_version_renumbers_the_later_ones(self):
        v2 = self.version(2)
        page = self.client.get(url("reviews_translationrevision_delete", v2.pk))
        self.assertEqual(page.status_code, 200)
        counts = dict(page.context["model_count"])
        # fix A (proposed v2) and issue C (on v2) go; fix B (on v2, proposed v3) is kept
        self.assertEqual(counts["reviewer reports"], 2)
        self.assertEqual(counts["maintainer decisions"], 1)
        self.assertEqual(counts["translation revisions"], 1)
        self.assertContains(page, "v3 becomes v2, v4 becomes v3")

        response = self.client.post(url("reviews_translationrevision_delete", v2.pk), {"post": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.history(), [(1, "Draft one."), (2, "Text three."), (3, "Text four.")])
        self.assertEqual(Review.objects.count(), 0)
        self.assertEqual(sorted(ReviewerReport.objects.values_list("description", flat=True)), ["Fix B", "Fix D"])
        # fix B now sits on v1 and still proposes the (renumbered) v2
        fix_b = ReviewerReport.objects.get(description="Fix B")
        self.assertEqual((fix_b.revision.version, fix_b.proposed_revision.version), (1, 2))

        # the review pages carry on: a new fix on the newest version makes v4
        self.fix(3, "Fix E", "Text five.")
        self.assertEqual(self.history()[-1], (4, "Text five."))

    def test_delete_the_newest_version(self):
        self.client.post(url("reviews_translationrevision_delete", self.version(4).pk), {"post": "yes"})
        self.assertEqual([v for v, _ in self.history()], [1, 2, 3])
        self.assertFalse(ReviewerReport.objects.filter(description="Fix D").exists())

    def test_bulk_delete_several_versions(self):
        ids = [self.version(2).pk, self.version(3).pk]
        response = self.client.post(url("reviews_translationrevision_changelist"),
                                    {"action": "delete_selected", ACTION_CHECKBOX_NAME: ids, "post": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.history(), [(1, "Draft one."), (2, "Text four.")])
        # fix D (on the deleted v3, proposing the kept v4) moves to v1
        fix_d = ReviewerReport.objects.get()
        self.assertEqual((fix_d.description, fix_d.revision.version, fix_d.proposed_revision.version),
                         ("Fix D", 1, 2))

    def test_version_one_goes_only_with_its_translation(self):
        v1 = self.version(1)
        self.assertEqual(self.client.get(url("reviews_translationrevision_delete", v1.pk)).status_code, 403)
        response = self.client.post(url("reviews_translationrevision_changelist"),
                                    {"action": "delete_selected", ACTION_CHECKBOX_NAME: [v1.pk, self.version(4).pk],
                                     "post": "yes"})
        self.assertContains(response, "version 1 goes only with its translation")
        self.assertEqual(TranslationRevision.objects.filter(translation_id=self.tr).count(), 4)

    def test_deleting_a_suggested_fix_deletes_its_version(self):
        fix_b = ReviewerReport.objects.get(description="Fix B")
        page = self.client.get(url("reviews_reviewerreport_delete", fix_b.pk))
        self.assertEqual(dict(page.context["model_count"])["translation revisions"], 1)
        self.assertContains(page, "v4 becomes v3")
        self.client.post(url("reviews_reviewerreport_delete", fix_b.pk), {"post": "yes"})
        self.assertEqual(self.history(), [(1, "Draft one."), (2, "Text two."), (3, "Text four.")])
        self.assertEqual(ReviewerReport.objects.get(description="Fix D").revision.version, 2)

    def test_a_plain_report_still_goes_on_its_own(self):
        issue = ReviewerReport.objects.get(description="Issue C")
        self.client.post(url("reviews_reviewerreport_delete", issue.pk), {"post": "yes"})
        self.assertEqual([v for v, _ in self.history()], [1, 2, 3, 4])
        self.assertFalse(ReviewerReport.objects.filter(pk=issue.pk).exists())

    def test_release_records_can_be_deleted(self):
        release = TranslationRelease.objects.create(source=self.source, language="en", released=True)
        response = self.client.post(url("reviews_translationrelease_delete", release.pk), {"post": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(TranslationRelease.objects.exists())
        self.assertTrue(Translation.objects.filter(pk=self.tr).exists())
