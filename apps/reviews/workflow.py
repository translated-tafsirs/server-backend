# the volunteer and maintainer workflow layer
# this file adds the volunteer reports and enforces the permissions of the three roles

"""Coordinates the transactional human-in-the-loop verification workflow.

Handles volunteer issue reports, proposed amendments, verification
recommendations, maintainer decisions and report resolution while reusing
the existing VerificationService domain logic.
"""

from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from verification.contracts import require_text
from verification.errors import (
    Conflict,
    InvalidInput,
    NotFound,
)

from .models import (
    Translation,
    TranslationRevision,
    ReviewerReport,
    ReportKind,
    ReportStatus,
)

from .permissions import (
    can_review,
    require_reviewer,
    require_maintainer,
)

from .repository import user_identity
from .visibility import is_public

# how many fixes a reader (not a reviewer of that language) can suggest in a day
READER_SUGGESTIONS_PER_DAY = 30
from .services import get_verification_service


def lock_translation(translation_id):

    try:
        return (
            Translation.objects
            .select_related("segment")
            .select_for_update(of=("self",))
            .get(pk=translation_id)
        )

    except Translation.DoesNotExist as exc:

        raise NotFound(
            "Translation not found."
        ) from exc


def get_revision(translation, version):

    if type(version) is not int or version < 1:

        raise InvalidInput(
            "Version must be a positive integer."
        )

    try:
        return translation.revisions.get(
            version=version
        )

    except TranslationRevision.DoesNotExist as exc:

        raise NotFound(
            "Revision not found."
        ) from exc


def close_reports(queryset, maintainer, status, comment):

    return queryset.filter(
        status=ReportStatus.OPEN
    ).update(
        status=status,
        resolved_by=maintainer,
        resolution_comment=comment,
        resolved_at=timezone.now(),
    )

# submit a volunteer report
@transaction.atomic
def submit_report(
    *,
    translation_id,
    version: int,
    reviewer,
    kind: str,
    description: str,
    new_text: str | None = None,
):

    translation = lock_translation(
        translation_id
    )

    if not can_review(reviewer, translation.language):
        # any signed-in reader can suggest a fix with new wording; it goes
        # into the review queue like a reviewer's fix
        version = reader_base_version(
            reviewer, translation, version, kind, new_text,
        )

    revision = get_revision(
        translation,
        version,
    )

    description = require_text(
        description,
        "Report description",
    )

    if kind not in ReportKind.values:

        raise InvalidInput(
            "Invalid report kind."
        )

    latest = translation.revisions.order_by(
        "-version"
    ).first()

    proposed_revision = None

    if kind == ReportKind.RECOMMENDATION:

        if new_text is not None:

            raise InvalidInput(
                "A verification recommendation "
                "cannot include an amendment."
            )

        if (
            revision.status != "pending"
            or revision.version != latest.version
        ):

            raise Conflict(
                "Only the latest pending revision "
                "can be recommended for verification."
            )

    if kind == ReportKind.ISSUE and new_text is not None:

        service = get_verification_service()

        amendment = service.amend(
            translation.segment.segment_id,
            translation.language,
            version,
            new_text,
            user_identity(reviewer),
            description,
        )

        proposed_revision = get_revision(
            translation,
            amendment.version,
        )

    return ReviewerReport.objects.create(
        revision=revision,
        reviewer=reviewer,
        kind=kind,
        description=description,
        proposed_revision=proposed_revision,
    )

def reader_base_version(reader, translation, version, kind, new_text):
    """Checks a reader's suggested fix and returns the version to base it on.

    Readers (signed in, not reviewers of the language) may only suggest new
    wording, on a passage readers can see, up to READER_SUGGESTIONS_PER_DAY
    a day. They see the published version: if a newer version was sent back,
    the fix is based on that one; if a fix is still waiting for review, they
    have to wait until a reviewer has checked it.
    """

    if not reader.is_authenticated or not reader.is_active:
        raise PermissionDenied("Sign in to suggest a fix.")

    if kind != ReportKind.ISSUE or new_text is None:
        raise PermissionDenied(
            "Readers can suggest new wording. Reviewing is for reviewers."
        )

    if not is_public(translation):
        raise NotFound("Translation not found.")

    since = timezone.now() - timedelta(days=1)
    if ReviewerReport.objects.filter(
        reviewer=reader, created_at__gte=since,
    ).count() >= READER_SUGGESTIONS_PER_DAY:
        raise Conflict(
            f"You have sent {READER_SUGGESTIONS_PER_DAY} suggestions "
            "today. Please try again tomorrow."
        )

    latest = translation.revisions.order_by("-version").first()

    if latest.status == "pending" and latest.version != version:
        raise Conflict(
            "A fix for this passage is already waiting for review. "
            "You can suggest another once a reviewer has checked it."
        )

    return latest.version


# maintainer decision

@transaction.atomic
def maintainer_decision(
    *,
    translation_id,
    version: int,
    maintainer,
    decision: str,
    comment: str,
):

    translation = lock_translation(
        translation_id
    )

    require_maintainer(
        maintainer,
        translation.language,
    )

    revision = get_revision(
        translation,
        version,
    )

    comment = require_text(
        comment,
        "Maintainer comment",
    )

    if decision not in ("approved", "rejected"):

        raise InvalidInput(
            "Invalid maintainer decision."
        )

    service = get_verification_service()

    key = translation.segment.segment_id
    language = translation.language
    identity = user_identity(maintainer)

    recommendations = ReviewerReport.objects.filter(
        revision=revision,
        kind=ReportKind.RECOMMENDATION,
    )

    if decision == "approved":

        if ReviewerReport.objects.filter(
            revision=revision,
            kind=ReportKind.ISSUE,
            status=ReportStatus.OPEN,
        ).exists():

            raise Conflict(
                "Resolve or dismiss outstanding "
                "issues before verifying this revision."
            )

        result = service.approve(
            key,
            language,
            version,
            identity,
            comment,
        )

        close_reports(
            recommendations,
            maintainer,
            ReportStatus.RESOLVED,
            comment,
        )

        close_reports(
            ReviewerReport.objects.filter(
                proposed_revision=revision
            ),
            maintainer,
            ReportStatus.RESOLVED,
            comment,
        )

    else:

        result = service.reject(
            key,
            language,
            version,
            identity,
            comment,
        )

        close_reports(
            recommendations,
            maintainer,
            ReportStatus.DISMISSED,
            comment,
        )

    return result

# resolve or dismiss a volunteer report
@transaction.atomic
def resolve_report(
    *,
    translation_id,
    report_id: int,
    maintainer,
    outcome: str,
    comment: str,
):

    translation = lock_translation(
        translation_id
    )

    require_maintainer(
        maintainer,
        translation.language,
    )

    try:
        report = (
            ReviewerReport.objects
            .select_related(
                "revision",
                "proposed_revision",
            )
            .get(
                pk=report_id,
                revision__translation=translation,
            )
        )

    except ReviewerReport.DoesNotExist as exc:

        raise NotFound(
            "Reviewer report not found."
        ) from exc

    if report.status != ReportStatus.OPEN:

        raise Conflict(
            "Report has already been closed."
        )

    comment = require_text(
        comment,
        "Resolution comment",
    )

    if outcome not in (
        ReportStatus.RESOLVED,
        ReportStatus.DISMISSED,
    ):

        raise InvalidInput(
            "Invalid report resolution."
        )

    if (
        report.proposed_revision is not None
        and report.proposed_revision.status == "pending"
    ):

        raise Conflict(
            "Decide on the proposed revision first."
        )

    # resolving a report just marks it handled: the maintainer decides the
    # problem was dealt with, whether or not a later version was approved
    close_reports(
        ReviewerReport.objects.filter(pk=report.pk),
        maintainer,
        outcome,
        comment,
    )

    report.refresh_from_db()

    return report