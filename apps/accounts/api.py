from django.contrib.auth import logout

from ninja import Router
from ninja.errors import HttpError
from ninja.security import django_auth

from verification.errors import Conflict, InvalidInput

from .models import ReviewerProfile
from .schemas import (
    AccountSchema,
    ReviewerApplicationSchema,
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

    return {
        "id": user.pk,
        "username": user.username,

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
    }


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


@router.post("/logout")
def sign_out(request):

    logout(request)

    return {
        "status": "logged_out"
    }