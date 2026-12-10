from tempfile import TemporaryDirectory
from unittest import TestCase

from verification.service import VerificationService


class PersistenceDemoTest(TestCase):

    def test_persist_and_restore(self):

        with TemporaryDirectory() as directory:

            service = VerificationService(directory)

            segment = "tafsir-test:2:1:seg-001"

            service.register({
                "segment_id": segment,
                "source_arabic": "القرآن كتاب هداية ورحمة",
                "english": "The Quran is a book of guidance and mercy."
            })

            service.approve(
                segment,
                "en",
                1,
                "reviewer_001",
                "Approved."
            )

            service.amend(
                segment,
                "en",
                1,
                "The Quran is a book of guidance and compassion.",
                "contributor_001",
                "Terminology improvement."
            )

            history = VerificationService(directory).history(
                segment,
                "en"
            )

            self.assertEqual(len(history), 2)

            self.assertEqual(
                history[0].status.value,
                "approved"
            )

            self.assertEqual(
                history[1].status.value,
                "pending"
            )

            self.assertEqual(
                len(history[0].reviews),
                1
            )