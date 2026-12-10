"""Exposes read-only Django Ninja endpoints for retrieving Quranic Surahs,
individual Ayahs and Ayahs belonging to a Surah.
"""

from django.shortcuts import get_object_or_404
from ninja import Router

from .models import Surah, Ayah
from .schemas import SurahSchema, AyahSchema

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