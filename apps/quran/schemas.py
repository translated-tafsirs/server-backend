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
    # Surah-file reciters: where this ayah starts and ends in the file at `url` (the same
    # file for every ayah of the surah); segments are counted from start_ms. None for a
    # file of its own.
    start_ms: int | None = None
    end_ms: int | None = None


class RecitationCreditSchema(Schema):
    name: str
    url: str


class ReciterSchema(Schema):
    # a Quran Foundation recitation id ("7"), or "c<id>" for a surah-file reciter
    id: str
    name: str
    style: str = ""


class RecitationSchema(Schema):
    """Recorded audio for a run of ayahs, in order: a file per ayah, or one surah file."""

    reciter: str
    reciter_id: str
    # True when the chosen reciter wasn't available and the default plays instead
    fallback: bool = False
    credits: list[RecitationCreditSchema]
    ayahs: list[RecitationAyahSchema]
