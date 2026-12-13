"""Defines Django Ninja response schemas for canonical Quranic Surah
and Ayah records.
"""

from ninja import Schema


class SurahSchema(Schema):
    number: int
    name_arabic: str 
    name_english: str 
    ayah_count: int

class AyahSchema(Schema):
    id: int
    surah_id: int 
    number: int
    verse_key: str
    arabic_text: str


class RecitationAyahSchema(Schema):
    verse_key: str
    url: str
    # QUL's word timings for this recording, [word position, start ms, end ms]; empty
    # when the QUL export isn't installed (audio-only fallback)
    segments: list[list[int]]
    source: str


class RecitationCreditSchema(Schema):
    name: str
    url: str


class ReciterSchema(Schema):
    id: int
    name: str
    style: str = ""


class RecitationSchema(Schema):
    """Recorded audio for a run of ayahs, one file per ayah, in order."""

    reciter: str
    reciter_id: int
    # True when the chosen reciter wasn't available and the default plays instead
    fallback: bool = False
    credits: list[RecitationCreditSchema]
    ayahs: list[RecitationAyahSchema]
