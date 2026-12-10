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