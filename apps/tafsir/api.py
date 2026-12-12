"""Exposes read-only Django Ninja endpoints for retrieving canonical Tafsir
sources, Arabic entries and commentary associated with Quranic Ayahs.
"""

from django.db.models import Prefetch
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

@router.get("/availability/{source_slug}/{surah_number}/{ayah_number}")
def commentary_availability(request, source_slug: str, surah_number: int, ayah_number: int):
    """Distinguish imported prose from known placeholders and absent coverage."""
    source = get_object_or_404(TafsirSource, slug=source_slug)
    ayah = get_object_or_404(Ayah, surah_id=surah_number, number=ayah_number)
    groups = list(source.entries.filter(ayahs=ayah).order_by('group_key').values_list('group_key', flat=True))
    unavailable = [key for key, members in source.metadata.get('unavailable_groups', {}).items()
                   if ayah.verse_key in members]
    return {'source': source.slug, 'ayah_key': ayah.verse_key,
            'status': 'available' if groups else 'source_unavailable' if unavailable else 'not_in_imported_corpus',
            'available_groups': groups, 'unavailable_groups': sorted(unavailable)}
