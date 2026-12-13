"""Exposes session-authenticated account endpoints for profile retrieval,
reviewer applications, CSRF token acquisition and local logout.

Provides the frontend with user roles and language-specific capabilities
while keeping permission enforcement within the backend.
"""

from django.contrib.auth import logout

from ninja import Router
from ninja.errors import HttpError
from ninja.security import django_auth

from django.middleware.csrf import get_token
from django.http import JsonResponse

from apps.reviews.api_errors import handle_review_errors
from verification.errors import Conflict, InvalidInput

from .approvals import decide, reviewer_list

from .authentication import display_name
from .models import ReviewerProfile
from .schemas import (
    AccountSchema,
    ManagedReviewerSchema,
    ReviewerApplicationSchema,
    ReviewerDecisionSchema,
)
from .services import apply_for_reviewer


router = Router(
    tags=["Accounts"],
    auth=django_auth,
)


def serialize_account(user):

    profile = (
        ReviewerProfile.objects
        .filter(user=user)
        .first()
    )

    role = "user"

    if profile and profile.status == "approved":
        if profile.languages.filter(
            can_decide=True
        ).exists():

            role = "maintainer"
        
        elif profile.languages.exists():

            role = "reviewer"

    return {
        "id": user.pk,
        "username": user.username,

        # The name shared by Quran ID, if any (None otherwise).
        "display_name": display_name(user),

        "quran_connected": (
            user.quran_subject is not None
        ),

        "reviewer_status": (
            profile.status
            if profile else None
        ),

        "reviewer_languages": (
            list(
                profile.languages
                .order_by("language")
                .values(
                    "language",
                    "can_decide",
                )
            )
            if profile else []
        ),

        "role": role,
    }


# this is what /accounts/me should now look like:
#   "username": "quran_example",
#    "quran_connected": true,
#    "role": "maintainer",
#    "reviewer_status": "approved",
#   "reviewer_languages": [
#        {
#            "language": "en",
#            "can_decide": true
#        },
#        {
#           "language": "hi",
#            "can_decide": false -- here the person is only a reviewer for hindi, but a maintainer for english
#        }
#    ]
#}


@router.get(
    "/me",
    response=AccountSchema,
)
def me(request):

    return serialize_account(request.user)


@router.post(
    "/reviewer/apply",
    response=AccountSchema,
)
def reviewer_apply(
    request,
    payload: ReviewerApplicationSchema,
):

    try:

        apply_for_reviewer(
            request.user,
            payload.languages,
        )

    except InvalidInput as exc:

        raise HttpError(
            400,
            str(exc),
        ) from exc

    except Conflict as exc:

        raise HttpError(
            409,
            str(exc),
        ) from exc

    return serialize_account(request.user)


# maintainers: applications and reviewers in their languages (reviewers.html)
@router.get(
    "/reviewers",
    response=list[ManagedReviewerSchema],
)
def list_reviewers(request):

    with handle_review_errors():

        return reviewer_list(request.user)


# approve, decline or remove one person (see approvals.py for the rules)
@router.post(
    "/reviewers/{profile_id}",
    response=ManagedReviewerSchema,
)
def decide_reviewer(
    request,
    profile_id: int,
    payload: ReviewerDecisionSchema,
):

    with handle_review_errors():

        return decide(request.user, profile_id, payload.action)


@router.post("/logout")
def sign_out(request):

    logout(request)

    return {
        "status": "logged_out"
    }

@router.get("/csrf")
def csrf_token(request):

    response = JsonResponse({
        "csrf_token": get_token(request)
    })

    response["Cache-Control"] = "no-store"

    return response