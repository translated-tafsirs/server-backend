"""Implements the Django ORM adapter for the framework-independent
TranslationRepository contract.

Maps ORM records to domain dataclasses, validates canonical Arabic sources,
and persists incremental revision changes using atomic transactions and
PostgreSQL row-level locking.
"""

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from typing import Iterator
from uuid import UUID
import re

from django.contrib.auth import get_user_model
from django.db import transaction

from apps.tafsir.models import TafsirSegment

from verification.contracts import require_text
from verification.errors import Conflict, InvalidInput, NotFound
from verification.languages import normalize_language

from verification.models import (
    Translation as DomainTranslation,
    TranslationRevision as DomainRevision,
    Review as DomainReview,
    VerificationStatus,
)

from .models import (
    Translation,
    TranslationRevision,
    Review,
)

from .validation import validate_qa_report


SYSTEM_AUTHOR = "translation_system"


def user_identity(user) -> str:

    if user.pk is None:
        raise InvalidInput("User must be saved.")

    return f"user:{user.pk}"


def resolve_user_id(identity: str) -> int:

    match = (
        re.fullmatch(r"user:([1-9][0-9]{0,18})", identity)
        if isinstance(identity, str)
        else None
    )

    if not match:
        raise InvalidInput(
            "Expected a Django user identity."
        )

    user_id = int(match.group(1))

    if user_id > 2**63 - 1:
        raise InvalidInput("Invalid user ID.")

    if not get_user_model().objects.filter(
        pk=user_id
    ).exists():
        raise NotFound("User does not exist.")

    return user_id

def to_domain(record: Translation) -> DomainTranslation:

    translation = DomainTranslation(
        id=str(record.pk),
        segment_id=record.segment.segment_id,
        language=record.language,
        source_arabic=record.segment.source_arabic,
    )

    revisions = (
        record.revisions
        .select_related("review")
        .order_by("version")
    )

    for row in revisions:

        revision = DomainRevision(
            version=row.version,
            text=row.text,
            author=(
                f"user:{row.author_id}"
                if row.author_id is not None
                else SYSTEM_AUTHOR
            ),
            qa_report=deepcopy(row.qa_report),
            amendment_reason=row.amendment_reason,
            status=VerificationStatus(row.status),
            created_at=row.created_at,
        )

        review = getattr(row, "review", None)

        if review is not None:

            revision.reviews.append(
                DomainReview(
                    reviewer=f"user:{review.reviewer_id}",
                    decision=VerificationStatus(
                        review.decision
                    ),
                    comment=review.comment,
                    created_at=review.created_at,
                )
            )

        if revision.status == VerificationStatus.PENDING:

            if revision.reviews:
                raise Conflict(
                    "Pending revision contains a final review."
                )

        elif (
            len(revision.reviews) != 1
            or revision.reviews[0].decision != revision.status
        ):
            raise Conflict(
                "Stored revision and review status disagree."
            )

        translation.revisions.append(revision)

    versions = [
        revision.version
        for revision in translation.revisions
    ]

    if not versions or versions != list(
        range(1, len(versions) + 1)
    ):
        raise Conflict("Invalid stored revision history.")

    return translation

class DjangoTranslationRepository:

    def _get_record(
        self,
        segment_id: str,
        language: str,
    ) -> Translation:

        try:

            return (
                Translation.objects
                .select_related("segment")
                .select_for_update(of=("self",))
                .get(
                    segment__segment_id=segment_id,
                    language=normalize_language(language),
                )
            )

        except Translation.DoesNotExist as exc:

            raise NotFound(
                "Translation not found for this "
                "segment and language."
            ) from exc

    @transaction.atomic
    def get(
        self,
        segment_id: str,
        language: str,
    ) -> DomainTranslation:

        record = self._get_record(
            segment_id,
            language,
        )

        return to_domain(record)

    @transaction.atomic
    def create(
        self,
        translation: DomainTranslation,
    ) -> None:

        language = normalize_language(
            translation.language
        )

        try:

            translation_id = UUID(translation.id)

        except (ValueError, TypeError, AttributeError) as exc:

            raise InvalidInput(
                "Invalid translation UUID."
            ) from exc

        if len(translation.revisions) != 1:

            raise InvalidInput(
                "New translations must contain "
                "one initial revision."
            )

        initial = translation.revisions[0]

        if (
            initial.version != 1
            or initial.author != SYSTEM_AUTHOR
            or initial.status != VerificationStatus.PENDING
            or initial.reviews
            or initial.amendment_reason
        ):

            raise InvalidInput(
                "Invalid initial revision."
            )

        try:

            segment = (
                TafsirSegment.objects
                .select_for_update()
                .get(
                    segment_id=translation.segment_id
                )
            )

        except TafsirSegment.DoesNotExist as exc:

            raise NotFound(
                "Canonical Tafsir segment not found."
            ) from exc

        if translation.source_arabic != segment.source_arabic:

            raise InvalidInput(
                "Arabic source does not match "
                "the canonical segment."
            )

        data, validated_segment = validate_qa_report(
            initial.qa_report,
            language,
        )

        if (
            validated_segment.pk != segment.pk
            or data.text != initial.text
            or data.language != language
        ):

            raise InvalidInput(
                "QA report does not match the translation."
            )

        if Translation.objects.filter(
            segment=segment,
            language=language,
        ).exists():

            raise Conflict(
                "Translation already exists."
            )

        if Translation.objects.filter(
            pk=translation_id
        ).exists():

            raise Conflict(
                "Translation UUID already exists."
            )

        record = Translation.objects.create(
            id=translation_id,
            segment=segment,
            language=language,
        )

        TranslationRevision.objects.create(
            translation=record,
            version=1,
            text=initial.text,
            author=None,
            qa_report=deepcopy(initial.qa_report),
            amendment_reason="",
            status=initial.status.value,
            created_at=initial.created_at,
        )

    @contextmanager
    def edit(
        self,
        segment_id: str,
        language: str,
    ) -> Iterator[DomainTranslation]:

        with transaction.atomic():

            record = self._get_record(
                segment_id,
                language,
            )

            original = to_domain(record)

            candidate = deepcopy(original)

            yield candidate

            self._persist_changes(
                record,
                original,
                candidate,
            )

    def _persist_changes(
        self,
        record: Translation,
        original: DomainTranslation,
        candidate: DomainTranslation,
    ) -> None:

        if (
            candidate.id,
            candidate.segment_id,
            candidate.language,
            candidate.source_arabic,
        ) != (
            original.id,
            original.segment_id,
            original.language,
            original.source_arabic,
        ):

            raise Conflict(
                "Translation identity and source "
                "cannot be changed."
            )

        before = original.revisions
        after = candidate.revisions

        # Case 1: New amendment
        if len(after) == len(before) + 1:

            if after[:-1] != before:

                raise Conflict(
                    "Existing revision history "
                    "cannot be modified."
                )

            self._append_revision(
                record,
                after[-1],
                expected_version=before[-1].version + 1,
            )

            return

        # Revision deletion or multiple additions
        if len(after) != len(before):

            raise Conflict(
                "Invalid revision history modification."
            )

        # Case 2: Existing revision reviewed
        changed = [
            (old, new)
            for old, new in zip(before, after)
            if old != new
        ]

        if not changed:
            return

        if len(changed) != 1:

            raise Conflict(
                "Only one revision can be reviewed "
                "per operation."
            )

        old, new = changed[0]

        self._persist_review(
            record,
            old,
            new,
            latest_version=before[-1].version,
        )

    def _append_revision(
        self,
        record: Translation,
        revision: DomainRevision,
        expected_version: int,
    ) -> None:

        if (
            revision.version != expected_version
            or revision.status != VerificationStatus.PENDING
            or revision.reviews
            or revision.qa_report is not None
        ):

            raise Conflict(
                "Invalid new amendment."
            )

        require_text(
            revision.text,
            "Translation",
        )

        require_text(
            revision.amendment_reason,
            "Amendment reason",
        )

        author_id = resolve_user_id(
            revision.author
        )

        TranslationRevision.objects.create(
            translation=record,
            version=revision.version,
            text=revision.text,
            author_id=author_id,
            qa_report=None,
            amendment_reason=revision.amendment_reason,
            status=revision.status.value,
            created_at=revision.created_at,
        )

    def _persist_review(
        self,
        record: Translation,
        old: DomainRevision,
        new: DomainRevision,
        latest_version: int,
    ) -> None:

        if (
            old.status != VerificationStatus.PENDING
            or old.reviews
        ):

            raise Conflict(
                "Revision has already been reviewed."
            )

        if new.status not in (
            VerificationStatus.APPROVED,
            VerificationStatus.REJECTED,
        ):

            raise Conflict(
                "Invalid review decision."
            )

        if len(new.reviews) != 1:

            raise Conflict(
                "Exactly one review is required."
            )

        if replace(
            old,
            status=new.status,
            reviews=new.reviews,
        ) != new:

            raise Conflict(
                "Review cannot modify revision content."
            )

        review = new.reviews[0]

        if review.decision != new.status:

            raise Conflict(
                "Review and revision status disagree."
            )

        if new.status == VerificationStatus.APPROVED:

            if new.version != latest_version:

                raise Conflict(
                    "Only the latest revision can be approved."
                )

            if review.reviewer == old.author:

                raise Conflict(
                    "Authors cannot approve their own revisions."
                )

        require_text(
            review.comment,
            "Review comment",
        )

        reviewer_id = resolve_user_id(
            review.reviewer
        )

        revision = record.revisions.get(
            version=old.version
        )

        Review.objects.create(
            revision=revision,
            reviewer_id=reviewer_id,
            decision=review.decision.value,
            comment=review.comment,
            created_at=review.created_at,
        )

        revision.status = new.status.value

        revision.save(
            update_fields=["status"]
        )