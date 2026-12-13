"""Defines Django Ninja response schemas for canonical Quranic Surah
and Ayah records.
"""

from ninja import Schema

from .recitation import recitation_url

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
    audio_url: str | None = None

    @staticmethod
    def resolve_audio_url(obj):
        return recitation_url(obj.verse_key)
