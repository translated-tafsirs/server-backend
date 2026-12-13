"""Server-side client for the Quran Foundation Content API (v4).

Authenticates with the OAuth 2.0 client-credentials grant and sends the
token in the ``x-auth-token`` header with ``x-client-id``, as the official
SDK does. The client secret never leaves the server: Quran Foundation does
not give browser clients Content scopes.
"""

import logging

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

TIMEOUT = 15
TOKEN_CACHE_KEY = "qf:token"
SCOPE_CACHE_KEY = "qf:scope"

LEGACY_SCOPE = "content"
# Audio (recitation files, word timings, reciters) needs content.audio.read.
GRANULAR_SCOPE = (
    "content.quran.read content.translations.read content.audio.read"
)
# For a client not approved for audio: text still works, the player falls
# back to the audio CDN without word timings.
TEXT_ONLY_SCOPE = "content.quran.read content.translations.read"


class ContentAPIError(Exception):
    """The Content API could not be reached or returned an error."""


class ContentAPINotConfigured(ContentAPIError):
    """QF_CLIENT_ID or QF_CLIENT_SECRET is not set."""


def is_configured() -> bool:
    return bool(settings.QF_CLIENT_ID and settings.QF_CLIENT_SECRET)


def _request_token(scope: str) -> requests.Response:
    return requests.post(
        f"{settings.QF_AUTH_URL}/oauth2/token",
        data={"grant_type": "client_credentials", "scope": scope},
        auth=(settings.QF_CLIENT_ID, settings.QF_CLIENT_SECRET),
        headers={"Accept": "application/json"},
        timeout=TIMEOUT,
    )


def _scopes_to_try() -> list[str]:
    if settings.QF_CONTENT_SCOPE:
        return [settings.QF_CONTENT_SCOPE]
    remembered = cache.get(SCOPE_CACHE_KEY)
    if remembered:
        return [remembered]
    # Older credentials hold "content"; newer ones hold granular scopes.
    return [LEGACY_SCOPE, GRANULAR_SCOPE, TEXT_ONLY_SCOPE]


def get_token() -> str:
    if not is_configured():
        raise ContentAPINotConfigured(
            "Quran Foundation Content API is not configured."
        )

    token = cache.get(TOKEN_CACHE_KEY)
    if token:
        return token

    for scope in _scopes_to_try():
        try:
            response = _request_token(scope)
        except requests.RequestException as exc:
            raise ContentAPIError("Token request failed.") from exc

        if response.status_code == 400 and "invalid_scope" in response.text:
            continue

        if response.status_code != 200:
            logger.warning(
                "Content API token request returned %s",
                response.status_code,
            )
            raise ContentAPIError("Token request was refused.")

        body = response.json()
        token = body["access_token"]
        lifetime = int(body.get("expires_in", 3600))
        cache.set(TOKEN_CACHE_KEY, token, max(lifetime - 60, 30))
        cache.set(SCOPE_CACHE_KEY, scope, None)
        return token

    raise ContentAPIError("No Content scope was granted to this client.")


def get(path: str, params: dict | None = None) -> dict:
    """GET ``/content/api/v4{path}`` and return the decoded JSON."""

    url = f"{settings.QF_API_URL}/content/api/v4{path}"

    for attempt in range(2):
        headers = {
            "Accept": "application/json",
            "x-auth-token": get_token(),
            "x-client-id": settings.QF_CLIENT_ID,
        }
        try:
            response = requests.get(
                url, params=params, headers=headers, timeout=TIMEOUT
            )
        except requests.RequestException as exc:
            raise ContentAPIError("Content API request failed.") from exc

        if response.status_code == 401 and attempt == 0:
            # Token expired or revoked: fetch a new one and retry once.
            cache.delete(TOKEN_CACHE_KEY)
            continue

        if response.status_code != 200:
            logger.warning(
                "Content API %s returned %s", path, response.status_code
            )
            raise ContentAPIError(
                f"Content API returned {response.status_code}."
            )

        return response.json()

    raise ContentAPIError("Content API refused the token.")
