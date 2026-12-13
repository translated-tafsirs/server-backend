"""Defines the PostgreSQL-backed ORM models for multilingual translations,
immutable revision histories, volunteer reports and maintainer decisions.

Separates translation identity, translated content, volunteer contributions
and final verification decisions while enforcing relational integrity.
"""

from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils import timezone

from verification.models import VerificationStatus


STATUS_CHOICES = [
    (status.value, status.name.title())
    for status in VerificationStatus
]

DECISION_CHOICES = [
    (status.value, status.name.title())
    for status in (
        VerificationStatus.APPROVED,
        VerificationStatus.REJECTED,
    )
]

class Translation(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid4,
        editable=False,
    )

    segment = models.ForeignKey(
        "tafsir.TafsirSegment",
        on_delete=models.PROTECT,
        related_name="translations",
    )

    language = models.CharField(
        max_length=35
    )

    class Meta:

        constraints = [
            models.UniqueConstraint(
                fields=["segment", "language"],
                name="unique_segment_translation_language",
            ),
        ]

    def __str__(self):
        return f"{self.segment.segment_id} [{self.language}]"

class TranslationRevision(models.Model):

    translation = models.ForeignKey(
        Translation,
        on_delete=models.PROTECT,
        related_name="revisions",
    )

    version = models.PositiveIntegerField()

    text = models.TextField()

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="translation_revisions",
    )

    qa_report = models.JSONField(
        null=True,
        blank=True,
    )

    amendment_reason = models.TextField(
        blank=True
    )

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default=VerificationStatus.PENDING.value,
    )

    created_at = models.DateTimeField(
        default=timezone.now,
        editable=False,
    )

    class Meta:

        ordering = ["version"]

        constraints = [
            models.UniqueConstraint(
                fields=["translation", "version"],
                name="unique_translation_revision_version",
            ),

            models.CheckConstraint(
                condition=models.Q(version__gte=1),
                name="positive_translation_revision_version",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    status__in=[
                        status.value
                        for status in VerificationStatus
                    ]
                ),
                name="valid_translation_revision_status",
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(
                        version=1,
                        author__isnull=True
                    )
                    |
                    models.Q(
                        version__gt=1,
                        author__isnull=False
                    )
                ),
                name="valid_translation_revision_author",
            ),
        ]

        indexes = [
            models.Index(
                fields=["status", "created_at"],
                name="revision_status_created_idx",
            ),
        ]

    def __str__(self):
        return f"{self.translation_id}:v{self.version}"

class Review(models.Model):

    revision = models.OneToOneField(
        TranslationRevision,
        on_delete=models.PROTECT,
        related_name="review",
    )

    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="translation_reviews",
    )

    decision = models.CharField(
        max_length=10,
        choices=DECISION_CHOICES,
    )

    comment = models.TextField()

    created_at = models.DateTimeField(
        default=timezone.now,
        editable=False,
    )

    class Meta:

        verbose_name = "maintainer decision"

        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    decision__in=[
                        VerificationStatus.APPROVED.value,
                        VerificationStatus.REJECTED.value,
                    ]
                ),
                name="valid_translation_review_decision",
            ),
        ]

    def __str__(self):
        return f"{self.revision_id}: {self.decision}"

class ReportKind(models.TextChoices):

    ISSUE = "issue", "Translation issue"
    RECOMMENDATION = "recommendation", "Recommend verification"


class ReportStatus(models.TextChoices):

    OPEN = "open", "Open"
    RESOLVED = "resolved", "Resolved"
    DISMISSED = "dismissed", "Dismissed"


class ReviewerReport(models.Model):

    revision = models.ForeignKey(
        TranslationRevision,
        on_delete=models.PROTECT,
        related_name="reviewer_reports",
    )

    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_reports",
    )

    kind = models.CharField(
        max_length=20,
        choices=ReportKind.choices,
    )

    description = models.TextField()

    proposed_revision = models.OneToOneField(
        TranslationRevision,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="volunteer_report",
    )

    status = models.CharField(
        max_length=15,
        choices=ReportStatus.choices,
        default=ReportStatus.OPEN,
    )

    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="resolved_reports",
    )

    resolution_comment = models.TextField(
        blank=True
    )

    resolved_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        default=timezone.now,
        editable=False,
    )

    class Meta:

        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["status", "kind"],
                name="report_status_kind_idx",
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    kind__in=ReportKind.values
                ),
                name="valid_reviewer_report_kind",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(kind="issue")
                    |
                    models.Q(
                        kind="recommendation",
                        proposed_revision__isnull=True,
                    )
                ),
                name="valid_report_proposal",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status="open",
                        resolved_by__isnull=True,
                        resolved_at__isnull=True,
                    )
                    |
                    models.Q(
                        status__in=[
                            "resolved",
                            "dismissed",
                        ],
                        resolved_by__isnull=False,
                        resolved_at__isnull=False,
                    )
                ),
                name="valid_report_resolution",
            ),
        ]

    def __str__(self):
        return (
            f"Report {self.pk}: "
            f"{self.kind} [{self.status}]"
        )

class TranslationRelease(models.Model):
    """A maintainer's decision to show one tafsir in one language to readers
    before every passage has been checked.

    Readers see a passage if its tafsir and language are released here, or if
    a maintainer approved that passage. Releasing does not mark anything as
    reviewed: unchecked passages still say "Not reviewed yet". With no row, or
    with ``released`` off, only approved passages are public.
    """

    source = models.ForeignKey(
        "tafsir.TafsirSource",
        on_delete=models.CASCADE,
        related_name="releases",
    )

    language = models.CharField(
        max_length=35
    )

    released = models.BooleanField(
        default=False
    )

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="translation_releases",
    )

    changed_at = models.DateTimeField(
        default=timezone.now,
    )

    note = models.TextField(
        blank=True
    )

    class Meta:

        ordering = ["source__name", "language"]

        constraints = [
            models.UniqueConstraint(
                fields=["source", "language"],
                name="unique_release_source_language",
            ),
        ]

    def __str__(self):
        state = "released" if self.released else "hidden"
        return f"{self.source.slug} [{self.language}]: {state}"
