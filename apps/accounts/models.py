"""Defines the custom Django user model, external Quran ID identity mapping,
reviewer applications and language-specific permission grants.

Separates external authentication from local application authorisation.
"""

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models

from verification.languages import normalize_language


class User(AbstractUser):

    quran_issuer = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        editable=False,
    )

    quran_subject = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        editable=False,
    )

    class Meta:

        constraints = [
            models.UniqueConstraint(
                fields=["quran_issuer", "quran_subject"],
                name="unique_quran_identity",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        quran_issuer__isnull=True,
                        quran_subject__isnull=True,
                    )
                    |
                    models.Q(
                        quran_issuer__isnull=False,
                        quran_subject__isnull=False,
                    )
                ),
                name="complete_quran_identity",
            ),
        ]


class ReviewerStatus(models.TextChoices):

    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    SUSPENDED = "suspended", "Suspended"


class ReviewerProfile(models.Model):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewer_profile",
    )

    status = models.CharField(
        max_length=15,
        choices=ReviewerStatus.choices,
        default=ReviewerStatus.PENDING,
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    # the last approve, decline or remove, by a maintainer on reviewers.html
    # (empty for changes made in the admin)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        editable=False,
    )

    decided_at = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
    )

    def __str__(self):
        return f"{self.user_id}: {self.status}"


class ReviewerLanguage(models.Model):

    profile = models.ForeignKey(
        ReviewerProfile,
        on_delete=models.CASCADE,
        related_name="languages",
    )

    language = models.CharField(
        max_length=35
    )

    can_decide = models.BooleanField(
        default=False
    )

    class Meta:

        constraints = [
            models.UniqueConstraint(
                fields=["profile", "language"],
                name="unique_reviewer_language",
            ),
        ]

    def clean(self):

        super().clean()

        from django.core.exceptions import ValidationError
        from verification.errors import InvalidInput

        try:
            self.language = normalize_language(
                self.language
            )
        except InvalidInput as exc:
            raise ValidationError({
                "language": str(exc)
            }) from exc

    def __str__(self):
        return f"{self.profile_id}: {self.language}"