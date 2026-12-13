"""Defines Django Ninja response schemas for canonical Quranic Surah
and Ayah records.
"""

from ninja import Schema

from .recitation import recitation_data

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
    audio_url: str | None = None
    audio_segments: list[list[int]]
    audio_source: str | None = None

    @staticmethod
    def resolve_audio_url(obj):
        return recitation_data(obj.verse_key)["audio_url"]

    @staticmethod
    def resolve_audio_segments(obj):
        return recitation_data(obj.verse_key)["audio_segments"]

    @staticmethod
    def resolve_audio_source(obj):
        return recitation_data(obj.verse_key)["audio_source"]
