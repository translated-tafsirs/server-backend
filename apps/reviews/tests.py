"""Tests the relational review models and database constraints, including
translation uniqueness, revision ordering, author relationships and
single-decision enforcement.
"""

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.tafsir.models import (
    TafsirSource,
    TafsirEntry,
    TafsirSegment,
)

from .models import (
    Translation,
    TranslationRevision,
    Review,
)


class ReviewModelTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        source = TafsirSource.objects.create(
            slug="test-tafsir",
            name="Test Tafsir",
        )

        cls.entry = TafsirEntry.objects.create(
            source=source,
            group_key="1:1",
            source_arabic="نص تجريبي",
        )

        cls.segment = TafsirSegment.objects.create(
            entry=cls.entry,
            segment_id="test-tafsir:1:1:seg-001",
            segment_order=1,
            source_arabic=cls.entry.source_arabic,
        )

        cls.translation = Translation.objects.create(
            segment=cls.segment,
            language="en",
        )

        cls.revision = TranslationRevision.objects.create(
            translation=cls.translation,
            version=1,
            text="Example text.",
        )

        cls.user = get_user_model().objects.create_user(
            username="reviewer"
        )

    def test_language_histories(self):

        Translation.objects.create(
            segment=self.segment,
            language="hi",
        )

        self.assertEqual(
            self.segment.translations.count(),
            2
        )

        with self.assertRaises(IntegrityError), transaction.atomic():

            Translation.objects.create(
                segment=self.segment,
                language="en",
            )

    def test_duplicate_segment_order(self):

        with self.assertRaises(IntegrityError), transaction.atomic():

            TafsirSegment.objects.create(
                entry=self.entry,
                segment_id="test-tafsir:1:1:other",
                segment_order=1,
                source_arabic="نص",
            )

    def test_duplicate_revision_version(self):

        with self.assertRaises(IntegrityError), transaction.atomic():

            TranslationRevision.objects.create(
                translation=self.translation,
                version=1,
                text="Duplicate",
            )

    def test_amendment_requires_author(self):

        with self.assertRaises(IntegrityError), transaction.atomic():

            TranslationRevision.objects.create(
                translation=self.translation,
                version=2,
                text="Amended",
            )

    def test_single_review(self):

        Review.objects.create(
            revision=self.revision,
            reviewer=self.user,
            decision="approved",
            comment="Accepted.",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():

            Review.objects.create(
                revision=self.revision,
                reviewer=self.user,
                decision="rejected",
                comment="Duplicate.",
            )