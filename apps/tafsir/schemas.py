"""Defines API response schemas for Tafsir sources and canonical Arabic
entries, including their relationships to Quranic Ayahs.
"""

from datetime import datetime
from ninja import Schema


class TafsirSourceSchema(Schema):
    id: int
    slug: str
    name: str
    author: str
    language: str
    source_url: str


class TafsirEntrySchema(Schema):
    id: int
    source: TafsirSourceSchema
    group_key: str
    source_arabic: str
    # QUL's original HTML: paragraphs, headings and Quran quotes, with
    # [[footnotes]]; empty if not kept. Format it with TT.arabic() on the page.
    source_html: str
    ayah_keys: list[str]
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def resolve_ayah_keys(obj):
        return [
            link.ayah.verse_key
            for link in obj.ayah_links.all()
        ]


class TafsirPassageSchema(Schema):
    """A tafsir entry without its text: which ayahs one passage covers."""

    id: int
    group_key: str
    ayah_keys: list[str]
    blank: bool

    @staticmethod
    def resolve_ayah_keys(obj):
        return [
            link.ayah.verse_key
            for link in obj.ayah_links.all()
        ]

    @staticmethod
    def resolve_blank(obj):
        # The author wrote nothing on these ayahs.
        return not obj.source_arabic

