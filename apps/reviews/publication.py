# powers the verification indicator below each translated segment in the frontend

"""Determines which translation revision is publicly displayed and derives
its current verification status.

Allows access to initial AI-generated translations while preventing pending
or rejected volunteer amendments from replacing published content.
"""

from django.db import transaction

from verification.errors import Conflict

from .models import (
    ReviewerReport,
    ReportKind,
    ReportStatus,
)

from .workflow import lock_translation


@transaction.atomic
def get_public_translation(translation_id):

    translation = lock_translation(
        translation_id
    )

    revisions = translation.revisions

    approved = (
        revisions.filter(status="approved")
        .order_by("-version")
        .first()
    )

    displayed = (
        approved
        if approved is not None
        else revisions.filter(version=1).first()
    )

    if displayed is None:

        raise Conflict(
            "Translation has no initial revision."
        )

    open_reports = ReviewerReport.objects.filter(
        revision=displayed,
        status=ReportStatus.OPEN,
    )

    has_issues = open_reports.filter(
        kind=ReportKind.ISSUE
    ).exists()

    has_recommendation = open_reports.filter(
        kind=ReportKind.RECOMMENDATION
    ).exists()

    pending_amendment = revisions.filter(
        version__gt=displayed.version,
        status="pending",
    ).exists()

    verified = displayed.status == "approved"

    if has_issues or displayed.status == "rejected":

        public_status = "issues_identified"

    elif verified:

        public_status = "verified"

    elif has_recommendation or pending_amendment:

        public_status = "under_review"

    else:

        public_status = "unverified"

    return {
        "id": str(translation.pk),
        "segment_id": translation.segment.segment_id,
        "language": translation.language,
        "text": displayed.text,
        "version": displayed.version,
        "verified": verified,
        "verification_status": public_status,
        "has_open_issues": has_issues,
        "has_pending_amendment": pending_amendment,
        "segment_order": translation.segment.segment_order,
        "source_arabic": translation.segment.source_arabic,
        "source_html": translation.segment.source_html,
    }