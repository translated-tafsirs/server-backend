"""Lets maintainers approve reviewer applications and remove reviewers,
on the review queue's Reviewers tab (reviewers.html), without the admin.

- A maintainer sees the applications and reviewers that share a language
  they maintain.
- Approving approves the whole application, every language asked for.
- Declining refuses it. Removing takes an approved reviewer's access away.
  Either can be undone by approving again.
- Nobody can remove themselves, or a maintainer: that stays with the admin.
"""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from verification.errors import InvalidInput, NotFound

from .authentication import display_name
from .models import ReviewerLanguage, ReviewerProfile, ReviewerStatus

ACTIONS = {
    # action: (statuses it applies to, the status it sets)
    "approve": (
        {ReviewerStatus.PENDING, ReviewerStatus.REJECTED, ReviewerStatus.SUSPENDED},
        ReviewerStatus.APPROVED,
    ),
    "decline": ({ReviewerStatus.PENDING}, ReviewerStatus.REJECTED),
    "remove": ({ReviewerStatus.APPROVED}, ReviewerStatus.SUSPENDED),
}


def maintained_languages(user):
    """The languages this user can decide on, as an approved maintainer."""

    if not user.is_authenticated or not user.is_active:
        return set()

    return set(
        ReviewerLanguage.objects
        .filter(
            profile__user_id=user.pk,
            profile__status=ReviewerStatus.APPROVED,
            can_decide=True,
        )
        .values_list("language", flat=True)
    )


def require_any_maintainer(user):

    languages = maintained_languages(user)

    if not languages:
        raise PermissionDenied("Only maintainers can manage reviewers.")

    return languages


def _name(user):
    return (display_name(user) or user.username) if user else None


def serialize_profile(profile, viewer):

    languages = sorted(
        profile.languages.all(),
        key=lambda language: language.language,
    )

    is_maintainer = any(language.can_decide for language in languages)

    return {
        "id": profile.pk,
        "name": _name(profile.user),
        "username": profile.user.username,
        "status": profile.status,
        "languages": [language.language for language in languages],
        "maintainer": is_maintainer,
        "applied_at": profile.created_at,
        "decided_at": profile.decided_at,
        "decided_by": _name(profile.decided_by),
        # what this viewer may do (the server checks again on POST)
        "actions": [
            action for action in ACTIONS
            if _allowed(profile, action, viewer, is_maintainer)
        ],
    }


def _allowed(profile, action, viewer, is_maintainer):

    statuses, _ = ACTIONS[action]

    if profile.status not in statuses:
        return False

    if action == "remove" and (is_maintainer or profile.user_id == viewer.pk):
        return False

    return True


def reviewer_list(user):
    """Applications and reviewers sharing a language this user maintains:
    waiting applications first (oldest first), then everyone else by name."""

    languages = require_any_maintainer(user)

    profiles = (
        ReviewerProfile.objects
        .filter(
            languages__language__in=languages,
            user__is_active=True,
        )
        .distinct()
        .select_related("user", "decided_by")
        .prefetch_related("languages")
    )

    rows = [serialize_profile(profile, user) for profile in profiles]

    return sorted(
        rows,
        key=lambda row: (
            row["status"] != ReviewerStatus.PENDING,
            row["applied_at"] if row["status"] == ReviewerStatus.PENDING else 0,
            (row["name"] or "").lower(),
        ),
    )


@transaction.atomic
def decide(user, profile_id, action):
    """Approve, decline or remove one profile. Maintainers of one of its
    languages only."""

    if action not in ACTIONS:
        raise InvalidInput("Unknown action.")

    languages = require_any_maintainer(user)

    profile = (
        ReviewerProfile.objects
        .select_for_update()
        .select_related("user")
        .filter(pk=profile_id, user__is_active=True)
        .first()
    )

    if profile is None:
        raise NotFound("Application not found.")

    theirs = list(profile.languages.all())

    if not languages & {language.language for language in theirs}:
        raise PermissionDenied(
            "You can only manage reviewers in the languages you maintain."
        )

    is_maintainer = any(language.can_decide for language in theirs)

    if not _allowed(profile, action, user, is_maintainer):
        if action == "remove" and profile.user_id == user.pk:
            raise PermissionDenied("You can't remove yourself.")
        if action == "remove" and is_maintainer:
            raise PermissionDenied("Maintainers can only be removed in the admin.")
        raise InvalidInput(
            f"This can't be done to an application that is {profile.status}."
        )

    profile.status = ACTIONS[action][1]
    profile.decided_by = user
    profile.decided_at = timezone.now()
    profile.save(update_fields=["status", "decided_by", "decided_at", "updated_at"])

    return serialize_profile(profile, user)
