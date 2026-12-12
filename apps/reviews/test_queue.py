"""Tests for the review queues: the AI translation view and the fixes view,
status filters, sorting, readable passage names and timestamps, plus the
fixes and report resolutions those pages rely on.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import ReviewerStatus
from apps.accounts.services import apply_for_reviewer
from apps.quran.models import Ayah, Surah
from apps.tafsir.models import (
    TafsirEntry,
    TafsirEntryAyah,
    TafsirSource,
)
from apps.tafsir.services import (
    SegmentInput,
    register_segments,
)

from .models import TranslationRevision
from .services import get_verification_service


QUEUE = "/api/v1/reviews/pending"


class ReviewQueueTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        User = get_user_model()

        cls.reviewer = User.objects.create_user(username="q_reviewer")
        cls.maintainer = User.objects.create_user(username="q_maintainer")

        for user in (cls.reviewer, cls.maintainer):
            profile = apply_for_reviewer(user, ["en"])
            profile.status = ReviewerStatus.APPROVED
            profile.save()

        cls.maintainer.reviewer_profile.languages.update(can_decide=True)

        surah = Surah.objects.create(
            number=2,
            name_arabic="البقرة",
            name_english="Al-Baqarah",
            ayah_count=286,
        )
        ayahs = {
            n: Ayah.objects.create(surah=surah, number=n, arabic_text="آية")
            for n in (2, 3, 4, 10)
        }

        cls.source = TafsirSource.objects.create(
            slug="queue-test",
            name="Queue Test Tafsir",
        )

        service = get_verification_service()

        def passage(key, numbers, text):
            entry = TafsirEntry.objects.create(
                source=cls.source,
                group_key=key,
                source_arabic="نص",
            )
            for position, n in enumerate(numbers, start=1):
                TafsirEntryAyah.objects.create(
                    entry=entry,
                    ayah=ayahs[n],
                    position=position,
                )
            segment = register_segments(
                tafsir_source=cls.source.slug,
                group_key=key,
                segments=[SegmentInput(entry.source_arabic)],
            )[0]
            return service.register({
                "segment_id": segment.segment_id,
                "source_arabic": segment.source_arabic,
                "language": "en",
                "translation": text,
            })

        # inserted out of order, so sorting by text would put 2:10 first
        cls.later = passage("2:10", [10], "Ayah ten.")
        cls.earlier = passage("2:2", [2, 3, 4], "Ayahs two to four.")

    def get(self, user=None, **params):
        self.client.force_login(user or self.reviewer)
        response = self.client.get(QUEUE, params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["items"]

    def post(self, user, path, payload):
        self.client.force_login(user)
        return self.client.post(
            f"/api/v1/reviews/translations/{path}",
            payload,
            content_type="application/json",
        )

    def fix(self, translation, version, text):
        return self.post(self.reviewer, f"{translation.id}/report", {
            "version": version,
            "kind": "issue",
            "description": "Better wording.",
            "new_text": text,
        })

    def ids(self, items):
        return [str(item["id"]) for item in items]

    def test_sorted_by_surah_and_ayah(self):

        items = self.get()

        self.assertEqual(
            self.ids(items),
            [str(self.earlier.id), str(self.later.id)],
        )

    def test_readable_names_and_timestamps(self):

        item = self.get()[0]

        self.assertEqual(item["source_name"], "Queue Test Tafsir")
        self.assertEqual(item["surah"], 2)
        self.assertEqual(item["surah_name"], "Al-Baqarah")
        self.assertEqual(item["reference"], "2:2-4")
        self.assertEqual(item["segment_order"], 1)
        self.assertEqual(item["segment_count"], 1)
        self.assertEqual(item["open_reports"], 0)
        self.assertIsNotNone(item["created_at"])
        self.assertIsNotNone(item["updated_at"])

        self.assertEqual(self.get()[1]["reference"], "2:10")

    def test_drafts_and_changes_views(self):

        self.assertEqual(self.fix(self.later, 1, "Ayah ten, better.").status_code, 201)

        drafts = self.get(view="drafts")
        changes = self.get(view="changes")

        self.assertEqual(self.ids(drafts), [str(self.earlier.id)])
        self.assertEqual(self.ids(changes), [str(self.later.id)])
        self.assertEqual(changes[0]["latest_version"], 2)
        self.assertEqual(changes[0]["open_reports"], 1)

    def test_recent_sort_puts_latest_activity_first(self):

        # make the earlier passage's draft older than the later one's
        TranslationRevision.objects.filter(
            translation_id=self.earlier.id
        ).update(created_at=timezone.now() - timedelta(days=2))
        TranslationRevision.objects.filter(
            translation_id=self.later.id
        ).update(created_at=timezone.now() - timedelta(days=1))

        self.assertEqual(
            self.ids(self.get(sort="recent")),
            [str(self.later.id), str(self.earlier.id)],
        )

        # a report on the earlier passage is newer activity
        self.post(self.reviewer, f"{self.earlier.id}/report", {
            "version": 1,
            "kind": "issue",
            "description": "Check this.",
        })

        self.assertEqual(
            self.ids(self.get(sort="recent")),
            [str(self.earlier.id), str(self.later.id)],
        )

    def test_approved_and_sent_back_stay_listed(self):

        approve = self.post(self.maintainer, f"{self.earlier.id}/approve", {
            "version": 1, "comment": "Good.",
        })
        self.assertEqual(approve.status_code, 200)

        reject = self.post(self.maintainer, f"{self.later.id}/reject", {
            "version": 1, "comment": "Missing a sentence.",
        })
        self.assertEqual(reject.status_code, 200)

        # neither is waiting for anyone, so the default view is empty
        self.assertEqual(self.get(), [])

        self.assertEqual(
            self.ids(self.get(status="approved")),
            [str(self.earlier.id)],
        )
        self.assertEqual(
            self.ids(self.get(status="sent_back")),
            [str(self.later.id)],
        )
        self.assertEqual(len(self.get(status="all")), 2)

    def test_reported_filter(self):

        self.post(self.reviewer, f"{self.later.id}/report", {
            "version": 1, "kind": "issue", "description": "Wrong term.",
        })

        self.assertEqual(
            self.ids(self.get(status="reported")),
            [str(self.later.id)],
        )

    def test_invalid_queue_options(self):

        self.client.force_login(self.reviewer)

        for params in (
            {"view": "everything"},
            {"status": "closed"},
            {"sort": "random"},
        ):
            response = self.client.get(QUEUE, params)
            self.assertEqual(response.status_code, 400, params)

    def test_sent_back_fix_can_be_fixed_again(self):

        self.assertEqual(self.fix(self.later, 1, "Ayah ten, v2.").status_code, 201)

        reject = self.post(self.maintainer, f"{self.later.id}/reject", {
            "version": 2, "comment": "Not quite.",
        })
        self.assertEqual(reject.status_code, 200)

        # the report stays open: the problem it raised is not solved yet
        sent_back = self.get(status="sent_back")
        self.assertEqual(self.ids(sent_back), [str(self.later.id)])
        self.assertEqual(sent_back[0]["open_reports"], 1)
        self.assertEqual(sent_back[0]["latest_status"], "rejected")

        # a new fix is based on the newest version, the one sent back
        response = self.fix(self.later, 2, "Ayah ten, v3.")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["proposed_version"], 3)

        self.assertEqual(
            self.ids(self.get(view="changes")),
            [str(self.later.id)],
        )

    def test_fix_length_not_capped_at_two_thousand(self):

        long_text = "word " * 1000

        response = self.fix(self.later, 1, long_text)

        self.assertEqual(response.status_code, 201, response.content)

    def test_resolve_closes_report_without_correction(self):

        report = self.post(self.reviewer, f"{self.later.id}/report", {
            "version": 1, "kind": "issue", "description": "Wrong term.",
        }).json()

        response = self.post(
            self.maintainer,
            f"{self.later.id}/reports/{report['id']}/resolve",
            {"outcome": "resolved", "comment": "Resolved by a maintainer."},
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "resolved")

    def test_resolve_recommendation_before_approval(self):

        report = self.post(self.reviewer, f"{self.later.id}/report", {
            "version": 1,
            "kind": "recommendation",
            "description": "Looks right.",
        }).json()

        response = self.post(
            self.maintainer,
            f"{self.later.id}/reports/{report['id']}/resolve",
            {"outcome": "resolved", "comment": "Resolved by a maintainer."},
        )

        self.assertEqual(response.status_code, 200, response.content)

    def test_detail_has_readable_names(self):

        self.client.force_login(self.reviewer)
        data = self.client.get(
            f"/api/v1/reviews/translations/{self.earlier.id}"
        ).json()

        self.assertEqual(data["source_name"], "Queue Test Tafsir")
        self.assertEqual(data["surah_name"], "Al-Baqarah")
        self.assertEqual(data["reference"], "2:2-4")
