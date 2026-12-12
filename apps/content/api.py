"""Public endpoints for languages and for ayah text and translations
served from the Quran Foundation Content API.
"""

from ninja import Router
from ninja.errors import HttpError

from apps.quran.models import Surah

from . import client, services
from .models import Language
from .schemas import ChapterVersesSchema, LanguageSchema

languages_router = Router(tags=["Languages"], auth=None)
content_router = Router(tags=["Content"], auth=None)


@languages_router.get("", response=list[LanguageSchema])
def list_languages(request):
    return services.active_languages()


def _language(code):
    lang = Language.objects.filter(code=code, is_active=True).first()
    if lang is None:
        raise HttpError(404, "Language not found.")
    return lang


@content_router.get(
    "/chapters/{chapter}/first-verse",
    response=ChapterVersesSchema,
)
def chapter_first_verse(request, chapter: int, language: str = "en"):
    """The first ayah of a chapter with its translation for ``language``:
    the preview on the surah list. ``verses`` holds one ayah."""

    if not 1 <= chapter <= 114:
        raise HttpError(404, "Chapter not found.")
    lang = _language(language)

    try:
        translation = services.resolve_translation(lang)
        verse = services.first_verse(
            chapter, translation["id"] if translation else None
        )
    except client.ContentAPINotConfigured as exc:
        raise HttpError(503, str(exc)) from exc
    except client.ContentAPIError as exc:
        raise HttpError(502, "Quran text is unavailable right now.") from exc

    return {
        "chapter": chapter,
        "language": lang.code,
        "direction": lang.direction,
        "translation": translation,
        "verses": [verse] if verse else [],
    }


@content_router.get(
    "/chapters/{chapter}/verses",
    response=ChapterVersesSchema,
)
def chapter_verses(
    request,
    chapter: int,
    language: str = "en",
    from_ayah: int | None = None,
    to_ayah: int | None = None,
):
    """Uthmani text of a chapter's ayahs, each with the ayah translation
    for ``language``. ``from_ayah`` and ``to_ayah`` narrow the range."""

    if not 1 <= chapter <= 114:
        raise HttpError(404, "Chapter not found.")

    lang = _language(language)

    try:
        translation = services.resolve_translation(lang)
        verses = services.chapter_verses(
            chapter, translation["id"] if translation else None
        )
    except client.ContentAPINotConfigured as exc:
        raise HttpError(503, str(exc)) from exc
    except client.ContentAPIError as exc:
        raise HttpError(502, "Quran text is unavailable right now.") from exc

    surah = Surah.objects.filter(number=chapter).first()
    last = surah.ayah_count if surah else len(verses)
    start = from_ayah or 1
    end = min(to_ayah or last, last)

    return {
        "chapter": chapter,
        "language": lang.code,
        "direction": lang.direction,
        "translation": translation,
        "verses": [v for v in verses if start <= v["number"] <= end],
    }
