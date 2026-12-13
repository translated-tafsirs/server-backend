"""Defines validated Django Ninja request and response schemas for the
translation review API.

Establishes the frontend-facing contract for volunteer reports, maintainer
decisions, revision histories, comparison results and public translations.
"""

from datetime import datetime
from typing import Literal, Annotated
from uuid import UUID

from ninja import Schema
from pydantic import Field


PositiveVersion = Annotated[
    int,
    Field(strict=True, ge=1)
]


# Incoming requests

class ReportInput(Schema):

    version: PositiveVersion

    kind: Literal["issue", "recommendation"]

    description: str = Field(
        min_length=1,
        max_length=10000,
    )

    new_text: str | None = Field(
        default=None,
        max_length=100000,
    )


class DecisionInput(Schema):

    version: PositiveVersion

    comment: str = Field(
        min_length=1,
        max_length=10000,
    )


class ReportResolutionInput(Schema):

    outcome: Literal["resolved", "dismissed"]

    comment: str = Field(
        min_length=1,
        max_length=10000,
    )


# Outgoing responses

class DecisionSchema(Schema):

    reviewer: str
    decision: str
    comment: str
    created_at: datetime


class RevisionSchema(Schema):

    version: int
    text: str
    author: str

    qa_report: dict | None

    amendment_reason: str
    status: str
    created_at: datetime

    reviews: list[DecisionSchema]


class TranslationDetailSchema(Schema):

    id: UUID
    segment_id: str
    source_arabic: str
    source_html: str
    language: str

    source_name: str
    surah: int | None
    surah_name: str
    reference: str

    latest_revision: RevisionSchema


class ComparisonSchema(Schema):

    operation: str
    old_text: str
    new_text: str


class ReviewerReportSchema(Schema):

    id: int

    translation_id: UUID
    revision_version: int
    proposed_version: int | None

    reviewer_id: int

    kind: str
    description: str
    status: str

    resolved_by_id: int | None
    resolution_comment: str

    created_at: datetime
    resolved_at: datetime | None


class ReviewQueueItemSchema(Schema):

    id: UUID
    segment_id: str
    language: str

    # readable names for the queue card
    source_name: str
    surah: int | None
    surah_name: str
    reference: str
    segment_order: int
    segment_count: int

    latest_version: int
    latest_status: str

    has_open_reports: bool
    open_reports: int
    has_pending_revision: bool

    # created_at is when the AI draft arrived, updated_at the last activity:
    # a new version, a report, a closed report or a decision
    created_at: datetime | None
    updated_at: datetime | None


class PublicTranslationSchema(Schema):

    id: UUID
    segment_id: str
    segment_order: int
    source_arabic: str
    source_html: str
    language: str

    text: str
    version: int

    verified: bool
    verification_status: str

    has_open_issues: bool
    has_pending_amendment: bool

    # False only for reviewers and maintainers looking at a passage readers
    # can't see yet (not released and not approved); readers never get those
    public: bool


# Releases: a maintainer shows one tafsir in one language to readers

class ReleaseSchema(Schema):

    source: str
    source_name: str
    language: str

    passages: int
    approved: int
    open_reports: int

    released: bool
    changed_at: datetime | None = None
    changed_by: str | None = None
    note: str = ""


class ReleaseInput(Schema):

    source: str = Field(min_length=1, max_length=150)
    language: str = Field(min_length=1, max_length=35)
    released: bool
    note: str = Field(default="", max_length=2000)


# A person's own suggested fixes, for My suggestions

class MySuggestionSchema(Schema):

    id: int
    translation_id: UUID
    language: str
    source_name: str
    surah: int | None = None
    surah_name: str = ""
    reference: str
    text: str
    description: str
    # waiting (for review), approved, sent_back (a maintainer rejected the
    # fix) or not_used (a reviewer dismissed it)
    state: str
    comment: str = ""
    created_at: datetime


# Paginated responses

class ReviewQueuePage(Schema):

    items: list[ReviewQueueItemSchema]
    next_offset: int | None


class ReviewerReportPage(Schema):

    items: list[ReviewerReportSchema]
    next_offset: int | None


class PublicTranslationPage(Schema):

    items: list[PublicTranslationSchema]
    next_offset: int | None