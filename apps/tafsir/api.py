"""Exposes read-only Django Ninja endpoints for retrieving canonical Tafsir
sources, Arabic entries and commentary associated with Quranic Ayahs.
"""

from django.db.models import Count, Min, Prefetch
from django.shortcuts import get_object_or_404
from ninja import Router

from apps.quran.models import Ayah

from .models import (
    TafsirSource,
    TafsirEntry,
    TafsirEntryAyah,
)

from .schemas import (
    TafsirSourceSchema,
    TafsirEntrySchema,
    TafsirPassageSchema,
)


router = Router(tags=["Tafsir"])


def entry_queryset():
    return TafsirEntry.objects.select_related(
        "source"
    ).prefetch_related(
        Prefetch(
            "ayah_links",
            queryset=TafsirEntryAyah.objects
            .select_related("ayah")
            .order_by("position"),
        )
    )


@router.get(
    "/sources",
    response=list[TafsirSourceSchema],
)
def list_sources(request):
    return TafsirSource.objects.all()


@router.get(
    "/sources/{slug}",
    response=TafsirSourceSchema,
)
def get_source(request, slug: str):
    return get_object_or_404(
        TafsirSource,
        slug=slug,
    )


@router.get(
    "/sources/{slug}/surahs/{surah_number}/entries",
    response=list[TafsirPassageSchema],
)
def list_surah_passages(request, slug: str, surah_number: int):
    """The passages of one source that cover a surah, in reading order."""

    source = get_object_or_404(TafsirSource, slug=slug)

    return (
        entry_queryset()
        .filter(source=source, ayahs__surah_id=surah_number)
        .annotate(first_ayah=Min("ayahs__number"))
        .order_by("first_ayah", "id")
        .distinct()
    )


@router.get(
    "/sources/{slug}/passage-counts",
    response=dict[int, int],
)
def passage_counts(request, slug: str):
    """For each surah, how many passages of this source have commentary.
    Blank passages are not counted; a surah with none is left out."""

    source = get_object_or_404(TafsirSource, slug=slug)
    rows = (
        TafsirEntryAyah.objects
        .filter(entry__source=source)
        .exclude(entry__source_arabic="")
        .values("ayah__surah_id")
        .annotate(n=Count("entry", distinct=True))
        .values_list("ayah__surah_id", "n")
    )
    return dict(rows)


@router.get(
    "/ayah/{surah_number}/{ayah_number}",
    response=list[TafsirEntrySchema],
)
def get_ayah_tafsir(
    request,
    surah_number: int,
    ayah_number: int,
    source: str | None = None,
):
    ayah = get_object_or_404(
        Ayah,
        surah_id=surah_number,
        number=ayah_number,
    )

    entries = entry_queryset().filter(
        ayahs=ayah
    )

    if source is not None:
        entries = entries.filter(
            source__slug=source
        )

    return entries.order_by(
        "source__slug",
        "group_key",
        "id",
    )


@router.get(
    "/entries/{entry_id}",
    response=TafsirEntrySchema,
)
def get_tafsir_entry(request, entry_id: int):
    return get_object_or_404(
        entry_queryset(),
        pk=entry_id,
    )