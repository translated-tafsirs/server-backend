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


class RecitationSchema(Schema):
    """Recorded audio for a run of ayahs, one file per ayah, in order."""

    reciter: str
    provider: str
    provider_url: str
    ayahs: list[RecitationAyahSchema]
