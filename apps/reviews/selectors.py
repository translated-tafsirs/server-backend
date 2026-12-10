# responsible for read operations, filtering and preparing data for the API
# this avoids putting lengthy database queries directly inside API endpoints

# we need a pending queue rather than just filtering for pending
# a previously verified translation may subsequently receive a volunteer issue report without an amendment

# if our queue only retrieved pending revisions, that report would never reach the maintainers

# our queue therefore includes a translation whenever it has at least one pending revision or an outstanding volunteer report.

# the queue also includes older pending revisions that may require rejection or closure. The existing verifier still prevents those outdated revisions from being approved.

# pagination also prevents the api from returning the entire multilingual corpus in one request

"""Contains read-side ORM queries, language-scoped review queues,
pagination and response serialization helpers.

Keeps database retrieval and filtering logic separate from HTTP endpoints
and transactional workflow services.
"""

from dataclasses import asdict

from django.core.exceptions import PermissionDenied
from django.db.models import Exists, OuterRef, Subquery

from apps.accounts.models import (
    ReviewerLanguage,
    ReviewerStatus,
)

from verification.errors import InvalidInput, NotFound
from verification.languages import normalize_language

from .models import (
    Translation,
    TranslationRevision,
    ReviewerReport,
    ReportStatus,
)

from .permissions import require_reviewer


def get_review_translation(user, translation_id):

    try:

        translation = (
            Translation.objects
            .select_related("segment")
            .get(pk=translation_id)
        )

    except Translation.DoesNotExist as exc:

        raise NotFound(
            "Translation not found."
        ) from exc

    require_reviewer(
        user,
        translation.language,
    )

    return translation


def allowed_languages(
    user,
    language=None,
    *,
    maintainers_only=False,
):

    if not user.is_authenticated or not user.is_active:

        raise PermissionDenied(
            "Authentication is required."
        )

    grants = ReviewerLanguage.objects.filter(
        profile__user_id=user.pk,
        profile__user__is_active=True,
        profile__status=ReviewerStatus.APPROVED,
    )

    if maintainers_only:

        grants = grants.filter(
            can_decide=True
        )

    languages = list(
        grants.values_list(
            "language",
            flat=True,
        )
    )

    if not languages:

        raise PermissionDenied(
            "No applicable review permissions."
        )

    if language is not None:

        language = normalize_language(language)

        if language not in languages:

            raise PermissionDenied(
                "Access to this language is denied."
            )

        return [language]

    return languages


def validate_pagination(offset, limit):

    if offset < 0 or offset > 100000:

        raise InvalidInput(
            "Invalid pagination offset."
        )

    if not 1 <= limit <= 100:

        raise InvalidInput(
            "Limit must be between 1 and 100."
        )


def paginate(queryset, offset, limit, serializer):

    validate_pagination(offset, limit)

    records = list(
        queryset[offset:offset + limit + 1]
    )

    has_more = len(records) > limit

    return {
        "items": [
            serializer(record)
            for record in records[:limit]
        ],
        "next_offset": (
            offset + limit
            if has_more else None
        ),
    }


def serialize_revision(revision):

    return asdict(revision)


def serialize_decision(decision):

    return asdict(decision)


def serialize_report(report):

    return {
        "id": report.pk,

        "translation_id": (
            report.revision.translation_id
        ),

        "revision_version": (
            report.revision.version
        ),

        "proposed_version": (
            report.proposed_revision.version
            if report.proposed_revision_id
            else None
        ),

        "reviewer_id": report.reviewer_id,

        "kind": report.kind,
        "description": report.description,
        "status": report.status,

        "resolved_by_id": report.resolved_by_id,
        "resolution_comment": (
            report.resolution_comment
        ),

        "created_at": report.created_at,
        "resolved_at": report.resolved_at,
    }


def serialize_queue_item(translation):

    return {
        "id": translation.pk,
        "segment_id": (
            translation.segment.segment_id
        ),
        "language": translation.language,

        "latest_version": translation.latest_version,
        "latest_status": translation.latest_status,

        "has_open_reports": (
            translation.has_open_reports
        ),
        "has_pending_revision": (
            translation.has_pending_revision
        ),
    }


def pending_queue(user, language=None):

    languages = allowed_languages(
        user,
        language,
    )

    latest_revision = (
        TranslationRevision.objects
        .filter(translation_id=OuterRef("pk"))
        .order_by("-version")
    )

    pending_revisions = (
        TranslationRevision.objects.filter(
            translation_id=OuterRef("pk"),
            status="pending",
        )
    )

    open_reports = ReviewerReport.objects.filter(
        revision__translation_id=OuterRef("pk"),
        status=ReportStatus.OPEN,
    )

    return (
        Translation.objects
        .select_related("segment")
        .filter(language__in=languages)
        .annotate(
            latest_version=Subquery(
                latest_revision.values("version")[:1]
            ),

            latest_status=Subquery(
                latest_revision.values("status")[:1]
            ),

            has_pending_revision=Exists(
                pending_revisions
            ),

            has_open_reports=Exists(
                open_reports
            ),
        )
        .filter(
            models_pending_or_open()
        )
        .order_by(
            "segment__segment_id",
            "language",
            "pk",
        )
    )


def models_pending_or_open():

    from django.db.models import Q

    return (
        Q(has_pending_revision=True)
        | Q(has_open_reports=True)
    )


def maintainer_reports(
    user,
    language=None,
    status="open",
):

    languages = allowed_languages(
        user,
        language,
        maintainers_only=True,
    )

    if status not in ReportStatus.values:

        raise InvalidInput(
            "Invalid report status."
        )

    return (
        ReviewerReport.objects
        .select_related(
            "revision",
            "proposed_revision",
        )
        .filter(
            revision__translation__language__in=languages,
            status=status,
        )
        .order_by("-created_at", "-pk")
    )