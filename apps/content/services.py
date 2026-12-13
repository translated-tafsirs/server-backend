"""Ayah text and ayah translations from the Content API, and language
listings for the frontend. Content API responses are cached.
"""

import html
import re

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count

from apps.reviews.models import Translation
from apps.reviews.visibility import visible_to_readers

from . import client
from .models import Language

PER_PAGE = 50

_FOOTNOTE = re.compile(r"<sup\b[^>]*>.*?</sup>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")


def clean_translation(text: str) -> str:
    """Remove footnote markers and HTML tags from a translation."""

    text = _FOOTNOTE.sub("", text or "")
    text = _TAG.sub("", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def translation_resources() -> list[dict]:
    key = "qf:resources:translations"
    resources = cache.get(key)
    if resources is None:
        data = client.get("/resources/translations")
        resources = data.get("translations", [])
        cache.set(key, resources, settings.QF_CACHE_SECONDS)
    return resources


def resolve_translation(language: Language) -> dict | None:
    """Return ``{"id", "name"}`` of the ayah translation for a language.

    Uses the language's configured ID if set; otherwise the first Content
    API translation whose language name matches. ``None`` if none exists.
    """

    try:
        resources = translation_resources()
    except client.ContentAPIError:
        if language.ayah_translation_id:
            return {"id": language.ayah_translation_id, "name": ""}
        raise

    if language.ayah_translation_id:
        for resource in resources:
            if resource.get("id") == language.ayah_translation_id:
                return {
                    "id": resource["id"],
                    "name": resource.get("name", ""),
                }
        return {"id": language.ayah_translation_id, "name": ""}

    wanted = language.name.strip().lower()
    matches = [
        r for r in resources
        if (r.get("language_name") or "").strip().lower() == wanted
    ]
    if not matches:
        return None
    first = min(matches, key=lambda r: r.get("id", 0))
    return {"id": first["id"], "name": first.get("name", "")}


def verse_row(verse: dict) -> dict:
    translations = verse.get("translations") or []
    return {
        "verse_key": verse["verse_key"],
        "number": verse["verse_number"],
        "text_uthmani": verse.get("text_uthmani", ""),
        "translation": clean_translation(
            translations[0].get("text", "")
        ) if translations else "",
    }


def first_verse(chapter: int, translation_id: int | None) -> dict | None:
    """The first ayah of a chapter: one Content API call, unlike
    ``chapter_verses``, which fetches the whole chapter."""

    whole = cache.get(f"qf:verses:{chapter}:{translation_id or 0}")
    if whole:
        return whole[0]

    key = f"qf:first-verse:{chapter}:{translation_id or 0}"
    verse = cache.get(key)
    if verse is not None:
        return verse

    params = {"fields": "text_uthmani", "per_page": 1, "page": 1}
    if translation_id:
        params["translations"] = translation_id
    data = client.get(f"/verses/by_chapter/{chapter}", params)
    verses = data.get("verses") or []
    verse = verse_row(verses[0]) if verses else None
    if verse is not None:
        cache.set(key, verse, settings.QF_CACHE_SECONDS)
    return verse


def chapter_verses(chapter: int, translation_id: int | None) -> list[dict]:
    """All verses of a chapter with Uthmani text and one translation."""

    key = f"qf:verses:{chapter}:{translation_id or 0}"
    verses = cache.get(key)
    if verses is not None:
        return verses

    verses = []
    page = 1
    while page:
        params = {
            "fields": "text_uthmani",
            "per_page": PER_PAGE,
            "page": page,
        }
        if translation_id:
            params["translations"] = translation_id

        data = client.get(f"/verses/by_chapter/{chapter}", params)

        verses.extend(verse_row(verse) for verse in data.get("verses", []))

        page = (data.get("pagination") or {}).get("next_page")

    cache.set(key, verses, settings.QF_CACHE_SECONDS)
    return verses


def active_languages() -> list[dict]:
    """Active languages with the number of tafsir entries readers can read
    in each (released or approved translations only)."""

    counts = dict(
        visible_to_readers(Translation.objects.all())
        .values("language")
        .annotate(n=Count("segment__entry", distinct=True))
        .values_list("language", "n")
    )

    return [
        {
            "code": language.code,
            "name": language.name,
            "native_name": language.native_name or language.name,
            "direction": language.direction,
            "translated_entries": counts.get(language.code, 0),
        }
        for language in Language.objects.filter(is_active=True)
    ]
