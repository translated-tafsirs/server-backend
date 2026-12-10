"""Validates incoming translation and QA payloads against the canonical
Arabic Tafsir segments stored in the database.

Extends framework-independent payload validation with database-level
source identity and Tafsir metadata checks.
"""

from apps.tafsir.models import TafsirSegment

from verification.contracts import (
    TranslationInput,
    require_text,
)
from verification.errors import InvalidInput, NotFound


def validate_canonical_source(
    segment_id: str,
    source_arabic: str,
) -> TafsirSegment:

    require_text(segment_id, "Segment ID")
    require_text(source_arabic, "Arabic source")

    try:

        segment = (
            TafsirSegment.objects
            .select_related("entry__source")
            .get(segment_id=segment_id)
        )

    except TafsirSegment.DoesNotExist as exc:

        raise NotFound(
            f"Unknown Tafsir segment: {segment_id}"
        ) from exc

    if source_arabic != segment.source_arabic:

        raise InvalidInput(
            "Submitted Arabic text does not match "
            "the canonical Tafsir segment."
        )

    return segment


def validate_qa_report(
    qa_report: dict,
    language: str | None = None,
) -> tuple[TranslationInput, TafsirSegment]:

    data = TranslationInput.from_report(
        qa_report,
        language,
    )

    segment = validate_canonical_source(
        data.segment_id,
        data.source_arabic,
    )

    if (
        "tafsir_source" in qa_report
        and qa_report["tafsir_source"]
        != segment.entry.source.slug
    ):
        raise InvalidInput(
            "Tafsir source mismatch."
        )

    if (
        "group_key" in qa_report
        and qa_report["group_key"]
        != segment.entry.group_key
    ):
        raise InvalidInput(
            "Tafsir group key mismatch."
        )

    return data, segment