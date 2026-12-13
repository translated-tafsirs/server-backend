from ninja import Schema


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


class ChapterVersesSchema(Schema):
    chapter: int
    language: str
    direction: str
    translation: AyahTranslationSchema | None
    verses: list[VerseSchema]
