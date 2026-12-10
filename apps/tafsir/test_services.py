"""Tests Tafsir segmentation registration, deterministic identifiers,
source preservation, idempotency and incompatible resegmentation protection.
"""

from django.test import TestCase

from verification.errors import (
    Conflict,
    InvalidInput,
    NotFound,
)

from .models import (
    TafsirEntry,
    TafsirSource,
    TafsirSegment,
)
from .services import SegmentInput, register_segments


class SegmentationServiceTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        source = TafsirSource.objects.create(
            slug="test-tafsir",
            name="Test Tafsir",
        )

        cls.entry = TafsirEntry.objects.create(
            source=source,
            group_key="1:1",
            source_arabic="النص الأول. النص الثاني.",
        )

    def register(self, segments):

        return register_segments(
            tafsir_source="test-tafsir",
            group_key="1:1",
            segments=segments,
        )

    def valid_segments(self):

        return [
            SegmentInput("النص الأول."),
            SegmentInput("النص الثاني."),
        ]

    def test_register_segments(self):

        segments = self.register(
            self.valid_segments()
        )

        self.assertEqual(len(segments), 2)

        self.assertEqual(
            segments[0].segment_id,
            "test-tafsir:1:1:seg-001",
        )

        self.assertEqual(
            segments[1].segment_id,
            "test-tafsir:1:1:seg-002",
        )

    def test_idempotent_registration(self):

        first = self.register(
            self.valid_segments()
        )

        second = self.register(
            self.valid_segments()
        )

        self.assertEqual(
            [s.pk for s in first],
            [s.pk for s in second],
        )

        self.assertEqual(
            TafsirSegment.objects.count(), 2
        )

    def test_modified_arabic_rejected(self):

        with self.assertRaises(InvalidInput):

            self.register([
                SegmentInput("النص الثالث.")
            ])

        self.assertEqual(
            TafsirSegment.objects.count(), 0
        )

    def test_incomplete_segmentation_rejected(self):

        with self.assertRaises(InvalidInput):

            self.register([
                SegmentInput("النص الأول.")
            ])

    def test_reordered_segments_rejected(self):

        with self.assertRaises(InvalidInput):

            self.register([
                SegmentInput("النص الثاني."),
                SegmentInput("النص الأول."),
            ])

    def test_resegmentation_blocked(self):

        self.register(self.valid_segments())

        with self.assertRaises(Conflict):

            self.register([
                SegmentInput(self.entry.source_arabic)
            ])

        self.assertEqual(
            TafsirSegment.objects.count(), 2
        )

    def test_missing_entry(self):

        with self.assertRaises(NotFound):

            register_segments(
                tafsir_source="unknown-source",
                group_key="1:1",
                segments=self.valid_segments(),
            )