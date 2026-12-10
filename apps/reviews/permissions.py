"""Defines language-specific authorisation rules for volunteer reviewers
and appointed maintainers.

Separates permission to contribute translation corrections from permission
to issue final verification decisions, independently of authentication.
"""

from django.core.exceptions import PermissionDenied

from apps.accounts.models import (
    ReviewerLanguage,
    ReviewerStatus,
)

from verification.languages import normalize_language


def can_review(user, language: str) -> bool:

    if not user.is_authenticated or not user.is_active:
        return False

    return ReviewerLanguage.objects.filter(
        profile__user_id=user.pk,
        profile__user__is_active=True,
        profile__status=ReviewerStatus.APPROVED,
        language=normalize_language(language),
    ).exists()


def can_decide(user, language: str) -> bool:

    if not user.is_authenticated or not user.is_active:
        return False

    return ReviewerLanguage.objects.filter(
        profile__user_id=user.pk,
        profile__user__is_active=True,
        profile__status=ReviewerStatus.APPROVED,
        language=normalize_language(language),
        can_decide=True,
    ).exists()


def require_reviewer(user, language: str) -> None:

    if not can_review(user, language):

        raise PermissionDenied(
            "You do not have reviewer access "
            "for this language."
        )


def require_decision_permission(
    user,
    language: str,
) -> None:

    if not can_decide(user, language):

        raise PermissionDenied(
            "You cannot approve or reject "
            "translations in this language."
        )

def can_maintain(user, language: str) -> bool:

    return can_decide(user, language)


def require_maintainer(user, language: str) -> None:

    if not can_maintain(user, language):

        raise PermissionDenied(
            "Maintainer permission is required "
            "for this language."
        )