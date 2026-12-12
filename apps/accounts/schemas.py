"""Defines the Django Ninja request and response contracts for account
information, reviewer applications and language-specific permissions.
"""

from ninja import Schema
from pydantic import Field


class ReviewerApplicationSchema(Schema):

    languages: list[str] = Field(
        min_length=1,
        max_length=20,
    )


class ReviewerLanguageSchema(Schema):

    language: str
    can_decide: bool


class AccountSchema(Schema):

    id: int
    username: str
    display_name: str | None
    quran_connected: bool
    reviewer_status: str | None
    reviewer_languages: list[ReviewerLanguageSchema]
    role: str