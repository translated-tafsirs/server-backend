"""Implements reviewer onboarding and application creation.

Validates requested review languages and creates reviewer profiles and
language grants transactionally without permitting self-assigned authority.
"""

from django.contrib.auth import get_user_model
from django.db import transaction

from verification.errors import Conflict, InvalidInput
from verification.languages import normalize_language

from .models import (
    ReviewerProfile,
    ReviewerLanguage,
)


@transaction.atomic
def apply_for_reviewer(user, languages):

    if not user.is_authenticated or not user.is_active:
        raise InvalidInput(
            "An authenticated user is required."
        )

    if not isinstance(languages, list) or not languages:
        raise InvalidInput(
            "Select at least one language."
        )

    if len(languages) > 20:
        raise InvalidInput(
            "Too many languages selected."
        )

    languages = sorted({
        normalize_language(language)
        for language in languages
    })

    User = get_user_model()

    user = (
        User.objects
        .select_for_update()
        .get(pk=user.pk)
    )

    if not user.is_active:
        raise InvalidInput("Account is inactive.")

    if ReviewerProfile.objects.filter(
        user=user
    ).exists():

        raise Conflict(
            "A reviewer application already exists."
        )

    profile = ReviewerProfile.objects.create(
        user=user
    )

    ReviewerLanguage.objects.bulk_create([
        ReviewerLanguage(
            profile=profile,
            language=language,
            can_decide=False,
        )
        for language in languages
    ])

    return profile