# standardisation api errors

"""Translates review-domain exceptions and permission failures into
consistent HTTP error responses for Django Ninja endpoints.

Preserves the separation between business logic and the HTTP transport layer.
"""

from contextlib import contextmanager

from django.core.exceptions import PermissionDenied

from ninja.errors import HttpError

from verification.errors import (
    InvalidInput,
    NotFound,
    Conflict,
)


@contextmanager
def handle_review_errors():

    try:

        yield

    except InvalidInput as exc:

        raise HttpError(
            400, str(exc)
        ) from exc

    except NotFound as exc:

        raise HttpError(
            404, str(exc)
        ) from exc

    except Conflict as exc:

        raise HttpError(
            409, str(exc)
        ) from exc

    except PermissionDenied as exc:

        raise HttpError(
            403, str(exc)
        ) from exc