from ninja import Schema

from apps.quran.recitation import recitation_data


class LanguageSchema(Schema):
    code: str
    name: str
    native_name: str
    direction: str
    translated_entries: int


class AyahTranslationSchema(Schema):
    id: int
    name: str


class VerseSchema(Schema):
    verse_key: str
    number: int
    text_uthmani: str
    translation: str
    audio_url: str | None = None
    audio_segments: list[list[int]]
    audio_source: str | None = None

    @staticmethod
    def resolve_audio_url(obj):
        return recitation_data(obj["verse_key"])["audio_url"]

    @staticmethod
    def resolve_audio_segments(obj):
        return recitation_data(obj["verse_key"])["audio_segments"]

    @staticmethod
    def resolve_audio_source(obj):
        return recitation_data(obj["verse_key"])["audio_source"]


class ChapterVersesSchema(Schema):
    chapter: int
    language: str
    direction: str
    translation: AyahTranslationSchema | None
    verses: list[VerseSchema]
