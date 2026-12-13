"""Exposes authenticated Django Ninja endpoints for the human review
workflow, including review queues, reports, revision history and decisions.

Delegates authorisation, domain validation and transactional persistence
to the appropriate application services.
"""

from uuid import UUID

from ninja import Router
from ninja.security import django_auth

from verification.errors import Conflict

from .api_errors import handle_review_errors

from .models import ReviewerReport

from .services import get_verification_service

from .releases import release_list, set_release

from .workflow import (
    submit_report,
    maintainer_decision,
    resolve_report,
)

from .selectors import (
    describe_segment,
    get_review_translation,
    pending_queue,
    maintainer_reports,
    paginate,
    serialize_report,
    serialize_revision,
    serialize_decision,
    serialize_queue_item,
)

from .schemas import (
    TranslationDetailSchema,
    RevisionSchema,
    ComparisonSchema,
    ReportInput,
    DecisionInput,
    ReportResolutionInput,
    DecisionSchema,
    ReviewerReportSchema,
    ReviewQueuePage,
    ReviewerReportPage,
    ReleaseSchema,
    ReleaseInput,
    MySuggestionSchema,
)


router = Router(
    tags=["Reviews"],
    auth=django_auth,
)


@router.get("/health", auth=None)
def review_health(request):

    return {"status": "ok"}

# retrieve the pending review queue
# returns only translations in languages that the authenticated reviewer or maintainer has permission to access
@router.get(
    "/pending",
    response=ReviewQueuePage,
)
def list_pending(
    request,
    language: str | None = None,
    view: str | None = None,
    status: str = "open",
    sort: str = "passage",
    offset: int = 0,
    limit: int = 50,
):

    # view: "drafts" (the AI version, not yet edited by a person) or
    # "changes" (a person has proposed a new version); omit for both
    # status: open, reported, approved, sent_back or all
    # sort: passage (surah and ayah order) or recent (last activity first)
    with handle_review_errors():

        return paginate(
            pending_queue(
                request.user,
                language,
                view,
                status,
                sort,
            ),
            offset,
            limit,
            serialize_queue_item,
        )

# returns the latest proposed revision, its QA report and its internal review information
@router.get(
    "/translations/{translation_id}",
    response=TranslationDetailSchema,
)
def translation_details(
    request,
    translation_id: UUID,
):

    with handle_review_errors():

        record = get_review_translation(
            request.user,
            translation_id,
        )

        service = get_verification_service()

        translation = service.get(
            record.segment.segment_id,
            record.language,
        )

        if not translation.revisions:

            raise Conflict(
                "Translation has no revisions."
            )

        return {
            "id": translation.id,
            "segment_id": translation.segment_id,
            "language": translation.language,
            "source_arabic": translation.source_arabic,
            "source_html": record.segment.source_html,
            **describe_segment(record.segment),

            "latest_revision": serialize_revision(
                translation.revisions[-1]
            ),
        }

# retrieve the revision history of a translation
@router.get(
    "/translations/{translation_id}/history",
    response=list[RevisionSchema],
)
def translation_history(
    request,
    translation_id: UUID,
):

    with handle_review_errors():

        translation = get_review_translation(
            request.user,
            translation_id,
        )

        history = get_verification_service().history(
            translation.segment.segment_id,
            translation.language,
        )

        return [
            serialize_revision(revision)
            for revision in history
        ]

# muiltilingual comparison functionality, compare two revision
# example: GET /api/v1/reviews/translations/{id}/compare?old_version=1&new_version=2
#{
#    "operation": "replace",
#    "old_text": "kindness",
#    "new_text": "mercy"
#}
@router.get(
    "/translations/{translation_id}/compare",
    response=list[ComparisonSchema],
)
def compare_translation(
    request,
    translation_id: UUID,
    old_version: int,
    new_version: int,
):

    with handle_review_errors():

        translation = get_review_translation(
            request.user,
            translation_id,
        )

        return get_verification_service().compare(
            translation.segment.segment_id,
            translation.language,
            old_version,
            new_version,
        )

# retrieve reports against a translation
@router.get(
    "/translations/{translation_id}/reports",
    response=ReviewerReportPage,
)
def translation_reports(
    request,
    translation_id: UUID,
    offset: int = 0,
    limit: int = 50,
):

    with handle_review_errors():

        translation = get_review_translation(
            request.user,
            translation_id,
        )

        reports = (
            ReviewerReport.objects
            .select_related(
                "revision",
                "proposed_revision",
            )
            .filter(
                revision__translation=translation
            )
            .order_by("-created_at", "-pk")
        )

        return paginate(
            reports,
            offset,
            limit,
            serialize_report,
        )

# the above allows volunteers to inspect previously reported concerns before submitting their own contributions

# submit volunteer reports and proposed amendments
@router.post(
    "/translations/{translation_id}/report",
    response={201: ReviewerReportSchema},
)
def create_report(
    request,
    translation_id: UUID,
    payload: ReportInput,
):

    with handle_review_errors():

        report = submit_report(
            translation_id=translation_id,
            version=payload.version,

            reviewer=request.user,

            kind=payload.kind,
            description=payload.description,
            new_text=payload.new_text,
        )

        return 201, serialize_report(report)

# the above endpoint supports 3 volunteer actions

# retrieve the maintainer's reports queue
@router.get(
    "/reports",
    response=ReviewerReportPage,
)
def list_reports(
    request,
    language: str | None = None,
    status: str = "open",
    offset: int = 0,
    limit: int = 50,
):

    with handle_review_errors():

        reports = maintainer_reports(
            request.user,
            language,
            status,
        )

        return paginate(
            reports,
            offset,
            limit,
            serialize_report,
        )

# accept a revision
@router.post(
    "/translations/{translation_id}/approve",
    response=DecisionSchema,
)
def approve_translation(
    request,
    translation_id: UUID,
    payload: DecisionInput,
):

    with handle_review_errors():

        decision = maintainer_decision(
            translation_id=translation_id,
            version=payload.version,

            maintainer=request.user,

            decision="approved",
            comment=payload.comment,
        )

        return serialize_decision(decision)

# dispute a revision
@router.post(
    "/translations/{translation_id}/reject",
    response=DecisionSchema,
)
def reject_translation(
    request,
    translation_id: UUID,
    payload: DecisionInput,
):

    with handle_review_errors():

        decision = maintainer_decision(
            translation_id=translation_id,
            version=payload.version,

            maintainer=request.user,

            decision="rejected",
            comment=payload.comment,
        )

        return serialize_decision(decision)
    
# resolve or dismiss a report
@router.post(
    "/translations/{translation_id}/reports/{report_id}/resolve",
    response=ReviewerReportSchema,
)
def resolve_reviewer_report(
    request,
    translation_id: UUID,
    report_id: int,
    payload: ReportResolutionInput,
):

    with handle_review_errors():

        report = resolve_report(
            translation_id=translation_id,
            report_id=report_id,

            maintainer=request.user,

            outcome=payload.outcome,
            comment=payload.comment,
        )

        return serialize_report(report)


# whole translations (one tafsir in one language) a maintainer can show to readers
# before every passage is checked; only the maintainer's own languages are listed
@router.get(
    "/releases",
    response=list[ReleaseSchema],
)
def list_releases(request):

    with handle_review_errors():

        return release_list(request.user)


# release (released: true) or withdraw (released: false) one tafsir in one language
@router.post(
    "/releases",
    response=ReleaseSchema,
)
def change_release(
    request,
    payload: ReleaseInput,
):

    with handle_review_errors():

        return set_release(
            request.user,
            payload.source,
            payload.language,
            payload.released,
            payload.note,
        )


# the signed-in person's own suggested fixes (readers and reviewers alike),
# newest first, for My suggestions; readers have no review queue
@router.get(
    "/my-suggestions",
    response=list[MySuggestionSchema],
)
def my_suggestions(request, limit: int = 100):

    reports = (
        ReviewerReport.objects
        .select_related(
            "revision__translation__segment__entry__source",
            "proposed_revision",
        )
        .filter(
            reviewer=request.user,
            kind="issue",
            proposed_revision__isnull=False,
        )
        .order_by("-created_at", "-pk")[:max(1, min(limit, 200))]
    )

    def comment(report):
        # the maintainer's decision comment, else the reviewer's reason for
        # dismissing it
        review = getattr(report.proposed_revision, "review", None)
        if review is not None:
            return review.comment
        return report.resolution_comment

    def state(report):
        status = report.proposed_revision.status
        if status == "approved":
            return "approved"
        if status == "rejected":
            return "sent_back"
        if report.status == "dismissed":
            return "not_used"
        return "waiting"

    return [
        {
            "id": report.pk,
            "translation_id": report.revision.translation_id,
            "language": report.revision.translation.language,
            **describe_segment(report.revision.translation.segment),
            "text": report.proposed_revision.text,
            "description": report.description,
            "state": state(report),
            "comment": comment(report),
            "created_at": report.created_at,
        }
        for report in reports
    ]

