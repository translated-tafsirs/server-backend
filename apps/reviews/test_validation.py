"""Tests canonical Arabic source validation and compatibility between
legacy English and multilingual QA payloads.
"""

from django.test import TestCase

from apps.tafsir.models import TafsirEntry, TafsirSource
from apps.tafsir.services import (
    SegmentInput,
    register_segments,
)

from verification.errors import InvalidInput, NotFound

from .validation import validate_qa_report


class CanonicalValidationTests(TestCase):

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
            tafsir_source="test-tafsir",
            group_key="1:1",
            segments=[
                SegmentInput("نص تجريبي")
            ],
        )[0]

    def report(self):

        return {
            "segment_id": self.segment.segment_id,
            "tafsir_source": "test-tafsir",
            "group_key": "1:1",
            "source_arabic": "نص تجريبي",
            "language": "EN",
            "translation": "Example text.",
        }

    def test_valid_report(self):

        data, segment = validate_qa_report(
            self.report()
        )

        self.assertEqual(data.language, "en")

        self.assertEqual(
            segment.pk,
            self.segment.pk,
        )

    def test_invalid_arabic(self):

        report = self.report()
        report["source_arabic"] = "نص مختلف"

        with self.assertRaises(InvalidInput):

            validate_qa_report(report)

    def test_missing_segment(self):

        report = self.report()
        report["segment_id"] = "unknown-segment"

        with self.assertRaises(NotFound):

            validate_qa_report(report)

    def test_wrong_source(self):

        report = self.report()
        report["tafsir_source"] = "wrong-source"

        with self.assertRaises(InvalidInput):

            validate_qa_report(report)

    def test_wrong_group_key(self):

        report = self.report()
        report["group_key"] = "2:1"

        with self.assertRaises(InvalidInput):

            validate_qa_report(report)

    def test_legacy_english_report(self):

        report = self.report()

        report["english"] = report.pop("translation")
        report.pop("language")

        data, _ = validate_qa_report(report)

        self.assertEqual(data.language, "en")