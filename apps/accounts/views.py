"""Handles browser-based Quran ID authentication redirects and callbacks.

Establishes authenticated Django sessions after successful identity
verification without implementing custom credential management.
"""

import logging
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from verification.errors import InvalidInput

from .authentication import (
    oauth,
    get_or_create_quran_user,
    names_from_claims,
    sign_in_scope,
    update_names,
)


logger = logging.getLogger(__name__)


def sign_in_failed(reason):
    """Back to the website's sign-in page, which explains what happened."""

    return redirect(f"/sign-in.html?error={reason}")


def redirect_host():
    """``scheme://host`` of QURAN_ID_REDIRECT_URI."""

    parts = urlsplit(settings.QURAN_ID_REDIRECT_URI)

    return parts.scheme, parts.netloc


def quran_id_configured():

    return bool(
        settings.QURAN_ID_CLIENT_ID
        and settings.QURAN_ID_CLIENT_SECRET
    )


@require_GET
@never_cache
def quran_login(request):

    if not quran_id_configured():

        return sign_in_failed("unavailable")

    # The session cookie that holds the sign-in state only comes back to the
    # host in QURAN_ID_REDIRECT_URI. Start sign-in on that host, so that
    # localhost and 127.0.0.1 (for example) cannot be mixed up.
    scheme, host = redirect_host()

    if host and request.get_host() != host:

        return redirect(f"{scheme}://{host}{request.get_full_path()}")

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
            scope=sign_in_scope(),
        )

    except Exception as exc:

        logger.warning(
            "Quran ID login failed: %s",
            type(exc).__name__,
        )

        return sign_in_failed("unavailable")


@require_GET
@never_cache
def quran_callback(request):

    if not quran_id_configured():

        return sign_in_failed("unavailable")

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

        return sign_in_failed("failed")

    try:

        user = get_or_create_quran_user(
            issuer=issuer,
            subject=subject,
        )

    except (InvalidInput, PermissionDenied):

        return sign_in_failed("denied")

    # Keep the name Quran ID shares, if any (needs the "profile" scope).
    first, last = names_from_claims(claims)

    granted = str(token.get("scope") or sign_in_scope())

    if not (first or last) and "profile" in granted.split():

        try:

            first, last = names_from_claims(
                oauth.quran.userinfo(token=token)
            )

        except Exception as exc:

            logger.info(
                "Quran ID userinfo unavailable: %s",
                type(exc).__name__,
            )

    update_names(user, first, last)

    login(
        request,
        user,
        backend=(
            "django.contrib.auth.backends.ModelBackend"
        ),
    )

    next_url = request.session.pop("quran_next", "")

    return redirect(next_url or "/api/v1/accounts/me")
