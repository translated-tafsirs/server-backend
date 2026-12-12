"""Deletes translations, tafsir entries and tafsir sources together with
everything under them, for the Django admin.

The models keep on_delete=PROTECT so that application code cannot remove
review history by accident. These helpers remove the protected records in
an order the database accepts, inside one transaction, and only the admin
calls them, after its confirmation page.

Each plan is a list of (model, queryset) pairs in delete order.
"""

from django.db import transaction
from django.db.models import Q

from apps.tafsir.models import (
    TafsirEntry,
    TafsirEntryAyah,
    TafsirSegment,
    TafsirSource,
)

from .models import (
    Review,
    ReviewerReport,
    Translation,
    TranslationRevision,
)


def translation_plan(translation_ids):

    ids = list(translation_ids)

    return [
        (
            ReviewerReport,
            ReviewerReport.objects.filter(
                Q(revision__translation_id__in=ids)
                | Q(proposed_revision__translation_id__in=ids)
            ),
        ),
        (
            Review,
            Review.objects.filter(
                revision__translation_id__in=ids
            ),
        ),
        (
            TranslationRevision,
            TranslationRevision.objects.filter(
                translation_id__in=ids
            ),
        ),
        (
            Translation,
            Translation.objects.filter(pk__in=ids),
        ),
    ]


def entry_plan(entry_ids):

    ids = list(entry_ids)

    translations = Translation.objects.filter(
        segment__entry_id__in=ids
    ).values_list("pk", flat=True)

    return translation_plan(translations) + [
        (
            TafsirSegment,
            TafsirSegment.objects.filter(entry_id__in=ids),
        ),
        (
            TafsirEntryAyah,
            TafsirEntryAyah.objects.filter(entry_id__in=ids),
        ),
        (
            TafsirEntry,
            TafsirEntry.objects.filter(pk__in=ids),
        ),
    ]


def source_plan(source_ids):

    ids = list(source_ids)

    entries = TafsirEntry.objects.filter(
        source_id__in=ids
    ).values_list("pk", flat=True)

    return entry_plan(entries) + [
        (
            TafsirSource,
            TafsirSource.objects.filter(pk__in=ids),
        ),
    ]


def count_plan(plan):

    # {model: number of rows}, leaving out models with nothing to delete
    counts = {}

    for model, queryset in plan:
        n = queryset.count()
        if n:
            counts[model] = n

    return counts


@transaction.atomic
def run_plan(plan):

    counts = {}

    for model, queryset in plan:
        # evaluate the ids first: later steps remove what the filters join on
        ids = list(queryset.values_list("pk", flat=True))
        if ids:
            model.objects.filter(pk__in=ids).delete()
            counts[model] = len(ids)

    return counts


@transaction.atomic
def delete_decisions(review_ids):

    # a revision with no decision must be pending again: the repository
    # refuses to load an approved or rejected revision without its decision
    reviews = Review.objects.filter(pk__in=list(review_ids))
    revision_ids = list(reviews.values_list("revision_id", flat=True))

    deleted = reviews.count()
    reviews.delete()

    TranslationRevision.objects.filter(
        pk__in=revision_ids
    ).update(status="pending")

    return deleted
