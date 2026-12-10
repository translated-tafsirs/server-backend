"""Configures Quran ID authentication using OAuth 2.0, OpenID Connect and
Authlib, and maps validated external identities to local Django accounts.

Uses issuer and subject identifiers rather than email addresses to
associate authenticated users with persistent application data.
"""

from uuid import uuid4

from authlib.integrations.django_client import OAuth

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.exceptions import PermissionDenied
from django.db import transaction

from verification.errors import InvalidInput


oauth = OAuth()

oauth.register(
    name="quran",
    client_id=settings.QURAN_ID_CLIENT_ID,
    client_secret=settings.QURAN_ID_CLIENT_SECRET,

    server_metadata_url=(
        settings.QURAN_ID_ISSUER
        + "/.well-known/openid-configuration"
    ),

    client_kwargs={
        "scope": "openid",
        "code_challenge_method": "S256",
        "token_endpoint_auth_method": "client_secret_basic",
    },
)


@transaction.atomic
def get_or_create_quran_user(
    *,
    issuer: str,
    subject: str,
):

    if issuer != settings.QURAN_ID_ISSUER:
        raise InvalidInput("Unexpected token issuer.")

    if (
        not isinstance(subject, str)
        or not subject.strip()
        or len(subject) > 255
    ):
        raise InvalidInput("Invalid Quran ID subject.")

    User = get_user_model()

    user, created = User.objects.get_or_create(
        quran_issuer=issuer,
        quran_subject=subject,

        defaults={
            "username": f"quran_{uuid4().hex}",
            "password": make_password(None),
        },
    )

    if not user.is_active:

        raise PermissionDenied(
            "This account is inactive."
        )

    return user