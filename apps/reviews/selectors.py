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


def ayah_reference(surah, start, last_surah, end, fallback):

    # "2:255", "2:1-5", or "2:286-3:2" for a passage across two surahs
    if surah is None:
        return fallback
    if last_surah != surah:
        return f"{surah}:{start}-{last_surah}:{end}"
    if start == end:
        return f"{surah}:{start}"
    return f"{surah}:{start}-{end}"


def describe_segment(segment):

    # readable names for one segment, for the review pages
    links = list(
        segment.entry.ayah_links
        .select_related("ayah", "ayah__surah")
        .order_by("ayah__surah_id", "ayah__number")
    )
    first = links[0].ayah if links else None
    last = links[-1].ayah if links else None
    return {
        "source_name": segment.entry.source.name,
        "surah": first.surah_id if first else None,
        "surah_name": (
            first.surah.name_english if first else ""
        ),
        "reference": ayah_reference(
            first.surah_id if first else None,
            first.number if first else None,
            last.surah_id if last else None,
            last.number if last else None,
            segment.entry.group_key,
        ),
    }


def serialize_queue_item(translation):

    surah = translation.first_surah
    reference = ayah_reference(
        surah,
        translation.first_ayah,
        translation.last_surah,
        translation.last_ayah,
        translation.segment.entry.group_key,
    )

    return {
        "id": translation.pk,
        "segment_id": (
            translation.segment.segment_id
        ),
        "language": translation.language,
        "source_name": (
            translation.segment.entry.source.name
        ),
        "surah": surah,
        "surah_name": translation.surah_name or "",
        "reference": reference,
        "segment_order": (
            translation.segment.segment_order
        ),
        "segment_count": translation.segment_count,
        "latest_version": translation.latest_version,
        "latest_status": translation.latest_status,
        "has_open_reports": (
            translation.has_open_reports
        ),
        "open_reports": translation.open_report_count,
        "has_pending_revision": (
            translation.has_pending_revision
        ),
        "created_at": translation.created_at,
        "updated_at": translation.updated_at,
    }


# queue views: "drafts" holds translations whose newest version is still the
# AI draft (version 1); "changes" holds those a person has already edited
QUEUE_VIEWS = ("drafts", "changes")

# queue statuses: "open" is everything waiting for someone (a pending version
# or an open report), the others filter on the newest version or on reports
QUEUE_STATUSES = (
    "open",
    "reported",
    "approved",
    "sent_back",
    "all",
)

QUEUE_SORTS = ("passage", "recent")


def pending_queue(
    user,
    language=None,
    view=None,
    status="open",
    sort="passage",
):
    from django.db.models import Count, F, IntegerField, Max
    from django.db.models.functions import Coalesce, Greatest

    from apps.tafsir.models import TafsirEntryAyah, TafsirSegment

    from .models import Review

    if view is not None and view not in QUEUE_VIEWS:
        raise InvalidInput("Invalid queue view.")
    if status not in QUEUE_STATUSES:
        raise InvalidInput("Invalid queue status.")
    if sort not in QUEUE_SORTS:
        raise InvalidInput("Invalid queue sort.")

    languages = allowed_languages(
        user,
        language,
    )
    latest_revision = (
        TranslationRevision.objects
        .filter(translation_id=OuterRef("pk"))
        .order_by("-version")
    )
    first_revision = (
        TranslationRevision.objects
        .filter(translation_id=OuterRef("pk"))
        .order_by("version")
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
    open_report_count = (
        ReviewerReport.objects
        .filter(
            revision__translation_id=OuterRef("pk"),
            status=ReportStatus.OPEN,
        )
        .order_by()
        .values("revision__translation_id")
        .annotate(n=Count("pk"))
        .values("n")
    )
    entry_ayahs = TafsirEntryAyah.objects.filter(
        entry_id=OuterRef("segment__entry_id")
    )
    first_ayah = entry_ayahs.order_by(
        "ayah__surah_id", "ayah__number"
    )
    last_ayah = entry_ayahs.order_by(
        "-ayah__surah_id", "-ayah__number"
    )
    segment_count = (
        TafsirSegment.objects
        .filter(entry_id=OuterRef("segment__entry_id"))
        .order_by()
        .values("entry_id")
        .annotate(n=Count("pk"))
        .values("n")
    )

    # last activity: a new version, a report, a closed report or a decision
    def newest(queryset, field):
        return Subquery(
            queryset
            .order_by()
            .values("translation_key")
            .annotate(at=Max(field))
            .values("at")
        )

    revision_at = newest(
        TranslationRevision.objects
        .filter(translation_id=OuterRef("pk"))
        .annotate(translation_key=F("translation_id")),
        "created_at",
    )
    report_at = newest(
        ReviewerReport.objects
        .filter(revision__translation_id=OuterRef("pk"))
        .annotate(translation_key=F("revision__translation_id")),
        "created_at",
    )
    resolved_at = newest(
        ReviewerReport.objects
        .filter(revision__translation_id=OuterRef("pk"))
        .annotate(translation_key=F("revision__translation_id")),
        "resolved_at",
    )
    decision_at = newest(
        Review.objects
        .filter(revision__translation_id=OuterRef("pk"))
        .annotate(translation_key=F("revision__translation_id")),
        "created_at",
    )

    queryset = (
        Translation.objects
        .select_related(
            "segment",
            "segment__entry",
            "segment__entry__source",
        )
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
            open_report_count=Coalesce(
                Subquery(
                    open_report_count,
                    output_field=IntegerField(),
                ),
                0,
            ),
            first_surah=Subquery(
                first_ayah.values("ayah__surah_id")[:1]
            ),
            first_ayah=Subquery(
                first_ayah.values("ayah__number")[:1]
            ),
            last_surah=Subquery(
                last_ayah.values("ayah__surah_id")[:1]
            ),
            last_ayah=Subquery(
                last_ayah.values("ayah__number")[:1]
            ),
            surah_name=Subquery(
                first_ayah.values("ayah__surah__name_english")[:1]
            ),
            segment_count=Coalesce(
                Subquery(
                    segment_count,
                    output_field=IntegerField(),
                ),
                1,
            ),
            created_at=Subquery(
                first_revision.values("created_at")[:1]
            ),
            revision_at=revision_at,
            report_at=report_at,
            resolved_at=resolved_at,
            decision_at=decision_at,
        )
        .annotate(
            # Greatest() returns NULL in PostgreSQL only if all are NULL,
            # but other databases return NULL if any is, so coalesce each
            updated_at=Greatest(
                F("revision_at"),
                Coalesce("report_at", "revision_at"),
                Coalesce("resolved_at", "revision_at"),
                Coalesce("decision_at", "revision_at"),
            ),
        )
    )

    if view == "drafts":
        queryset = queryset.filter(latest_version=1)
    elif view == "changes":
        queryset = queryset.filter(latest_version__gt=1)

    if status == "open":
        queryset = queryset.filter(models_pending_or_open())
    elif status == "reported":
        queryset = queryset.filter(has_open_reports=True)
    elif status == "approved":
        queryset = queryset.filter(latest_status="approved")
    elif status == "sent_back":
        queryset = queryset.filter(latest_status="rejected")

    if sort == "recent":
        return queryset.order_by(
            F("updated_at").desc(nulls_last=True),
            "pk",
        )
    return queryset.order_by(
        F("first_surah").asc(nulls_last=True),
        "first_ayah",
        "segment__entry__source__name",
        "segment__segment_order",
        "language",
        "pk",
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