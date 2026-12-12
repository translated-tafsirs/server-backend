"""Handles browser-based Quran ID authentication redirects and callbacks.

Establishes authenticated Django sessions after successful identity
verification without implementing custom credential management.
"""

from django.shortcuts import render
import logging

from django.conf import settings
from django.contrib.auth import login
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from verification.errors import InvalidInput

from .authentication import (
    oauth,
    get_or_create_quran_user,
)


logger = logging.getLogger(__name__)


def quran_id_configured():

    return bool(
        settings.QURAN_ID_CLIENT_ID
        and settings.QURAN_ID_CLIENT_SECRET
    )


@require_GET
@never_cache
def quran_login(request):

    if not quran_id_configured():

        return JsonResponse(
            {"detail": "Quran ID is not configured."},
            status=503,
        )

    # Remember where to send the user after sign-in (same site only).
    next_url = request.GET.get("next", "")

    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        request.session["quran_next"] = next_url

    else:
        request.session.pop("quran_next", None)

    try:

        return oauth.quran.authorize_redirect(
            request,
            settings.QURAN_ID_REDIRECT_URI,
        )

    except Exception as exc:

        logger.warning(
            "Quran ID login failed: %s",
            type(exc).__name__,
        )

        return JsonResponse(
            {"detail": "Unable to initiate sign-in."},
            status=502,
        )


@require_GET
@never_cache
def quran_callback(request):

    if not quran_id_configured():

        return JsonResponse(
            {"detail": "Quran ID is not configured."},
            status=503,
        )

    try:

        token = oauth.quran.authorize_access_token(
            request
        )

        # Authlib provides these claims after validating
        # the OpenID Connect ID token.
        claims = token.get("userinfo")

        if not token.get("id_token") or not claims:

            raise InvalidInput(
                "Verified identity claims are missing."
            )

        if not claims.get("nonce"):

            raise InvalidInput(
                "OpenID Connect nonce is missing."
            )

        issuer = claims.get("iss")
        subject = claims.get("sub")

    except Exception as exc:

        logger.warning(
            "Quran ID callback failed: %s",
            type(exc).__name__,
        )

        return JsonResponse(
            {"detail": "Quran ID authentication failed."},
            status=400,
        )

    try:

        user = get_or_create_quran_user(
            issuer=issuer,
            subject=subject,
        )

    except (InvalidInput, PermissionDenied):

        return JsonResponse(
            {"detail": "Account authentication denied."},
            status=403,
        )

    login(
        request,
        user,
        backend=(
            "django.contrib.auth.backends.ModelBackend"
        ),
    )

    next_url = request.session.pop("quran_next", "")

    return redirect(next_url or "/api/v1/accounts/me")
