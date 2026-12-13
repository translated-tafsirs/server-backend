"""Exposes read-only Django Ninja endpoints for retrieving Quranic Surahs,
individual Ayahs and Ayahs belonging to a Surah.
"""

from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError

from . import recitation
from .models import Surah, Ayah
from .schemas import SurahSchema, AyahSchema, RecitationSchema, ReciterSchema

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
def surah_recitation(request, number: int, from_ayah: int = 1, to_ayah: int | None = None,
                     reciter: str | None = None):
    """Recorded audio for ayahs from_ayah..to_ayah of a surah, for the reader's passage
    player: a file per ayah, or one surah file with each ayah's place in it, and word
    timings where they exist.
    Streamed by the browser (see recitation.py); this server only supplies the
    addresses."""

    count = recitation.ayah_count(number)
    if count is None:
        raise HttpError(404, "Surah not found.")
    to_ayah = count if to_ayah is None else to_ayah
    if not 1 <= from_ayah <= to_ayah <= count:
        raise HttpError(400, f"Ayahs must be within 1 to {count}.")
    if reciter is not None and reciter not in {r["id"] for r in recitation.reciters()}:
        raise HttpError(400, "Unknown reciter.")
    return recitation.passage(number, from_ayah, to_ayah, reciter)


@router.get(
    "/reciters",
    response=list[ReciterSchema],
)
def list_reciters(request):
    """Reciters for the player's menu: Quran Foundation's recitations and surah-file
    reciters (as on quran.com), or only the default
    (Mishary Rashid Alafasy) when Quran Foundation isn't available."""

    return recitation.reciters()

