"""Integration tests for the Django repository and VerificationService.

Verifies ORM persistence, revision immutability, approval and rejection,
transaction rollback, and PostgreSQL concurrency protection.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.tafsir.models import TafsirSource, TafsirEntry
from apps.tafsir.services import SegmentInput, register_segments

from verification.errors import Conflict, InvalidInput, NotFound
from verification.models import VerificationStatus

from .models import Translation, TranslationRevision, Review
from .repository import DjangoTranslationRepository, user_identity
from .services import get_verification_service

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import (
    connection,
    close_old_connections,
    connections,
)
from django.test import TransactionTestCase

class DjangoRepositoryTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        source = TafsirSource.objects.create(
            slug="test-tafsir",
            name="Test Tafsir",
        )

        TafsirEntry.objects.create(
            source=source,
            group_key="1:1",
            source_arabic="نص تجريبي",
        )

        cls.segment = register_segments(
            tafsir_source=source.slug,
            group_key="1:1",
            segments=[
                SegmentInput("نص تجريبي")
            ],
        )[0]

        User = get_user_model()

        cls.author = User.objects.create_user(
            username="author"
        )

        cls.reviewer = User.objects.create_user(
            username="reviewer"
        )

    def setUp(self):

        self.service = get_verification_service()

        self.key = self.segment.segment_id

        self.author_identity = user_identity(
            self.author
        )

        self.reviewer_identity = user_identity(
            self.reviewer
        )

        self.report = {
            "segment_id": self.key,
            "source_arabic": "نص تجريبي",
            "language": "EN",
            "translation": "Example text.",
            "overall_risk": "high",
        }

    def register(self):

        return self.service.register(
            self.report
        )

    def amend(self):

        return self.service.amend(
            self.key,
            "en",
            1,
            "Improved example text.",
            self.author_identity,
            "Improved wording.",
        )

    def approve(self, version):

        return self.service.approve(
            self.key,
            "en",
            version,
            self.reviewer_identity,
            "Approved.",
        )

    def test_registration(self):

        domain = self.register()

        record = Translation.objects.get(
            pk=domain.id
        )

        revision = record.revisions.get(
            version=1
        )

        self.assertEqual(record.language, "en")
        self.assertEqual(revision.text, "Example text.")
        self.assertIsNone(revision.author)
        self.assertEqual(revision.qa_report, self.report)

    def test_duplicate_registration(self):

        self.register()

        with self.assertRaises(Conflict):

            self.register()

        self.assertEqual(
            Translation.objects.count(), 1
        )

    def test_invalid_source_rejected(self):

        self.report["source_arabic"] = "نص مختلف"

        with self.assertRaises(InvalidInput):

            self.register()

        self.assertEqual(
            Translation.objects.count(), 0
        )

    def test_amendment(self):

        self.register()

        self.amend()

        revision = TranslationRevision.objects.get(
            version=2
        )

        self.assertEqual(
            revision.author_id,
            self.author.pk,
        )

        self.assertEqual(
            revision.status,
            "pending",
        )

        self.assertIsNone(revision.qa_report)

        self.assertEqual(
            TranslationRevision.objects.count(), 2
        )

    def test_approval_workflow(self):

        self.register()

        self.approve(1)

        self.amend()

        approved = self.service.approved(
            self.key, "en"
        )

        self.assertEqual(approved.version, 1)

        self.approve(2)

        approved = self.service.approved(
            self.key, "en"
        )

        self.assertEqual(approved.version, 2)

        self.assertEqual(
            Review.objects.count(), 2
        )

    def test_rejection(self):

        self.register()

        self.approve(1)

        self.amend()

        self.service.reject(
            self.key,
            "en",
            2,
            self.reviewer_identity,
            "Insufficient accuracy.",
        )

        revision = TranslationRevision.objects.get(
            version=2
        )

        self.assertEqual(
            revision.status,
            "rejected",
        )

        self.assertEqual(
            revision.review.decision,
            "rejected",
        )

        self.assertEqual(
            self.service.approved(
                self.key, "en"
            ).version,
            1,
        )

    def test_self_approval_rejected(self):

        self.register()

        self.amend()

        with self.assertRaises(Conflict):

            self.service.approve(
                self.key,
                "en",
                2,
                self.author_identity,
                "Self approval.",
            )

        self.assertEqual(
            Review.objects.count(), 0
        )

    def test_stale_amendment_rejected(self):

        self.register()

        self.amend()

        with self.assertRaises(Conflict):

            self.amend()

        self.assertEqual(
            TranslationRevision.objects.count(), 2
        )

    def test_unknown_author_rolls_back(self):

        self.register()

        with self.assertRaises(NotFound):

            self.service.amend(
                self.key,
                "en",
                1,
                "Another translation.",
                "user:999999999",
                "Invalid contributor.",
            )

        self.assertEqual(
            TranslationRevision.objects.count(), 1
        )

    def test_invalid_reviewer_rolls_back(self):

        self.register()

        with self.assertRaises(NotFound):

            self.service.approve(
                self.key,
                "en",
                1,
                "user:999999999",
                "Invalid reviewer.",
            )

        revision = TranslationRevision.objects.get(
            version=1
        )

        self.assertEqual(
            revision.status,
            "pending",
        )

        self.assertEqual(
            Review.objects.count(), 0
        )

    def test_new_service_loads_persisted_data(self):

        self.register()

        self.approve(1)

        restored = get_verification_service()

        approved = restored.approved(
            self.key,
            "en",
        )

        self.assertEqual(
            approved.status,
            VerificationStatus.APPROVED,
        )

        self.assertEqual(
            approved.text,
            "Example text.",
        )

    def test_compare_revisions(self):

        self.register()

        self.amend()

        changes = self.service.compare(
            self.key,
            "en",
            1,
            2,
        )

        self.assertTrue(
            any(
                change["operation"] != "equal"
                for change in changes
            )
        )

    def test_repository_blocks_history_overwrite(self):

        self.register()

        repository = DjangoTranslationRepository()

        with self.assertRaises(Conflict):

            with repository.edit(
                self.key, "en"
            ) as translation:

                translation.revisions[0].text = "Tampered."

        revision = TranslationRevision.objects.get(
            version=1
        )

        self.assertEqual(
            revision.text,
            "Example text.",
        )

@skipUnless(
    connection.vendor == "postgresql",
    "Requires PostgreSQL row-level locking.",
)
class ConcurrentRevisionTests(TransactionTestCase):

    def test_concurrent_amendments(self):

        source = TafsirSource.objects.create(
            slug="concurrent-test",
            name="Concurrency test",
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

        User = get_user_model()

        users = [
            User.objects.create_user(username="author_a"),
            User.objects.create_user(username="author_b"),
        ]

        identities = [
            user_identity(user)
            for user in users
        ]

        service = get_verification_service()

        service.register({
            "segment_id": segment.segment_id,
            "source_arabic": segment.source_arabic,
            "english": "Original translation.",
        })

        barrier = Barrier(2)

        def worker(identity):

            close_old_connections()

            try:

                local_service = get_verification_service()

                barrier.wait(timeout=10)

                local_service.amend(
                    segment.segment_id,
                    "en",
                    1,
                    f"Amendment by {identity}",
                    identity,
                    "Concurrent amendment.",
                )

                return "success"

            except Conflict:

                return "conflict"

            finally:

                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:

            results = list(
                executor.map(worker, identities)
            )

        self.assertCountEqual(
            results,
            ["success", "conflict"],
        )

        self.assertEqual(
            TranslationRevision.objects.count(),
            2,
        )