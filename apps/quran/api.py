"""Exposes read-only Django Ninja endpoints for retrieving Quranic Surahs,
individual Ayahs and Ayahs belonging to a Surah.
"""

from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError

from . import recitation
from .models import Surah, Ayah
from .schemas import SurahSchema, AyahSchema, RecitationSchema

router = Router(tags=["Quran"])

@router.get("/surahs", response=list[SurahSchema])
def list_surahs(request):
    return Surah.objects.all()


@router.get("/surahs/{number}", response=SurahSchema)
def get_surah(request, number: int):
    return get_object_or_404(Surah, number=number)


@router.get(
    "/surahs/{number}/ayahs",
    response=list[AyahSchema],
)
def list_surah_ayahs(request, number: int):
    surah = get_object_or_404(Surah, number=number)
    return surah.ayahs.all()


@router.get(
    "/ayah/{surah_number}/{ayah_number}",
    response=AyahSchema,
)
def get_ayah(request, surah_number: int, ayah_number: int):
    return get_object_or_404(
        Ayah,
        surah_id=surah_number,
        number=ayah_number,
    )


@router.get(
    "/surahs/{number}/recitation",
    response=RecitationSchema,
)
def surah_recitation(request, number: int, from_ayah: int = 1, to_ayah: int | None = None):
    """Recorded audio for ayahs from_ayah..to_ayah of a surah, one file per ayah,
    for the reader's passage player. Streamed by the browser from the provider's
    CDN (see recitation.py); this server only supplies the addresses."""

    count = recitation.ayah_count(number)
    if count is None:
        raise HttpError(404, "Surah not found.")
    to_ayah = count if to_ayah is None else to_ayah
    if not 1 <= from_ayah <= to_ayah <= count:
        raise HttpError(400, f"Ayahs must be within 1 to {count}.")
    return {
        "reciter": recitation.RECITER,
        "provider": recitation.PROVIDER,
        "provider_url": recitation.PROVIDER_URL,
        "ayahs": [
            {"verse_key": f"{number}:{a}", "url": recitation.recitation_url(f"{number}:{a}")}
            for a in range(from_ayah, to_ayah + 1)
        ],
    }

