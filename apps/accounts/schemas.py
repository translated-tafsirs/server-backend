"""Defines the Django Ninja request and response contracts for account
information, reviewer applications and language-specific permissions.
"""

from datetime import datetime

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

class ReviewerDecisionSchema(Schema):

    # approve (an application, or someone declined or removed),
    # decline (an application) or remove (an approved reviewer)
    action: str


class ManagedReviewerSchema(Schema):

    id: int
    name: str
    username: str
    # pending, approved, rejected (declined) or suspended (removed)
    status: str
    languages: list[str]
    maintainer: bool
    applied_at: datetime
    decided_at: datetime | None
    decided_by: str | None
    # what the signed-in maintainer may do: approve, decline, remove
    actions: list[str]
