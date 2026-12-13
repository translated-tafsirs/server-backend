from ninja import Schema

from apps.quran.recitation import recitation_url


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

    @staticmethod
    def resolve_audio_url(obj):
        return recitation_url(obj["verse_key"])


class ChapterVersesSchema(Schema):
    chapter: int
    language: str
    direction: str
    translation: AyahTranslationSchema | None
    verses: list[VerseSchema]
