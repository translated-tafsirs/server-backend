"""Exposes unauthenticated, read-only endpoints for retrieving translated
Tafsir segments and their verification status.

Returns public translation data without exposing internal QA assessments,
reviewer identities or unpublished amendments.
"""

from uuid import UUID

from django.db.models import BooleanField, ExpressionWrapper
from ninja import Router

from apps.tafsir.models import TafsirEntry

from verification.errors import NotFound
from verification.languages import normalize_language

from .models import Translation
from .publication import get_public_translation
from .visibility import public_q, sees_hidden

from .api_errors import handle_review_errors
from .selectors import paginate

from .schemas import (
    PublicTranslationSchema,
    PublicTranslationPage,
)

# the front end can retrieve the english translations of tafsir entry 120 by using:
# GET /api/v1/translations/by-entry/120?language=en

# readers only get passages a maintainer released (whole translation) or approved;
# reviewers and maintainers get every passage in their languages. "public" says which.

# the verified field indicates historical maintainer approval
# the verification_status indicates the current public facing status of a segment of a tafsir

router = Router(
    tags=["Translations"],
    auth=None,
)


@router.get(
    "/by-entry/{entry_id}",
    response=PublicTranslationPage,
)
def translations_by_entry(
    request,
    entry_id: int,
    language: str = "en",
    offset: int = 0,
    limit: int = 50,
):

    with handle_review_errors():

        language = normalize_language(language)

        if not TafsirEntry.objects.filter(
            pk=entry_id
        ).exists():

            raise NotFound(
                "Tafsir entry not found."
            )

        translations = (
            Translation.objects
            .filter(
                segment__entry_id=entry_id,
                language=language,
            )
            .annotate(
                public=ExpressionWrapper(
                    public_q(),
                    output_field=BooleanField(),
                )
            )
            .order_by(
                "segment__segment_order",
                "pk",
            )
        )

        if not sees_hidden(request.user, language):
            translations = translations.filter(public=True)

        return paginate(
            translations,
            offset,
            limit,
            lambda translation: {
                **get_public_translation(translation.pk),
                "public": translation.public,
            },
        )


@router.get(
    "/{translation_id}",
    response=PublicTranslationSchema,
)
def public_translation(
    request,
    translation_id: UUID,
):

    with handle_review_errors():

        translation = (
            Translation.objects
            .filter(pk=translation_id)
            .annotate(
                public=ExpressionWrapper(
                    public_q(),
                    output_field=BooleanField(),
                )
            )
            .first()
        )

        if translation is None or not (
            translation.public
            or sees_hidden(request.user, translation.language)
        ):
            # a hidden passage looks the same as a missing one to readers
            raise NotFound(
                "Translation not found."
            )

        return {
            **get_public_translation(translation.pk),
            "public": translation.public,
        }