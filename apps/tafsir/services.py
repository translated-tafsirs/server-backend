"""Registers ordered Tafsir segments against existing canonical Arabic
entries.

Validates complete source coverage, generates stable segment identifiers,
and prevents incompatible resegmentation using transactional writes.
"""

from dataclasses import dataclass

from django.db import transaction

from verification.contracts import require_text
from verification.errors import Conflict, InvalidInput, NotFound

from .models import TafsirEntry, TafsirSegment


@dataclass(frozen=True)
class SegmentInput:
    source_arabic: str
    segment_kind: str = "prose"


def build_segment_id(
    entry: TafsirEntry,
    segment_order: int,
) -> str:

    return (
        f"{entry.source.slug}:"
        f"{entry.group_key}:"
        f"seg-{segment_order:03d}"
    )


def validate_segmentation(
    source_arabic: str,
    segments: list[SegmentInput],
) -> None:

    if not segments:
        raise InvalidInput(
            "At least one segment is required."
        )

    cursor = 0

    for segment in segments:

        text = require_text(
            segment.source_arabic,
            "Segment Arabic text",
        )

        kind = require_text(
            segment.segment_kind,
            "Segment kind",
        )

        if len(kind) > 50:
            raise InvalidInput(
                "Segment kind exceeds maximum length."
            )

        start = source_arabic.find(text, cursor)

        if start == -1:
            raise InvalidInput(
                "Segment does not match the original Arabic source."
            )

        skipped = source_arabic[cursor:start]

        if skipped.strip():
            raise InvalidInput(
                "Segmentation skips original source content."
            )

        cursor = start + len(text)

    if source_arabic[cursor:].strip():
        raise InvalidInput(
            "Segmentation does not cover the complete source."
        )


@transaction.atomic
def register_segments(
    *,
    tafsir_source: str,
    group_key: str,
    segments: list[SegmentInput],
) -> list[TafsirSegment]:

    try:

        entry = (
            TafsirEntry.objects
            .select_for_update()
            .select_related("source")
            .get(
                source__slug=tafsir_source,
                group_key=group_key,
            )
        )

    except TafsirEntry.DoesNotExist as exc:

        raise NotFound(
            f"Tafsir entry not found: "
            f"{tafsir_source}:{group_key}"
        ) from exc

    validate_segmentation(
        entry.source_arabic,
        segments,
    )

    candidates = [
        TafsirSegment(
            entry=entry,
            segment_id=build_segment_id(entry, order),
            segment_order=order,
            segment_kind=segment.segment_kind,
            source_arabic=segment.source_arabic,
        )
        for order, segment in enumerate(segments, start=1)
    ]

    existing = list(
        entry.segments.order_by("segment_order")
    )

    if existing:

        # Existing IDs are immutable, including IDs registered before the
        # current naming convention. Compare boundaries and order, not names.
        def signature(segment):
            return (
                segment.segment_order,
                segment.segment_kind,
                segment.source_arabic,
            )

        if (
            [signature(s) for s in existing]
            == [signature(s) for s in candidates]
        ):
            return existing

        raise Conflict(
            "This Tafsir entry already has a different "
            "segmentation. Existing segments cannot be replaced."
        )

    return TafsirSegment.objects.bulk_create(candidates)