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
            counts[model] = counts.get(model, 0) + n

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


# ---- One version of a translation, for the admin ----
# A translation's versions must run 1, 2, 3… (the repository refuses a gap),
# so deleting a version moves the later ones down one number. Version 1, the
# AI draft, only goes with its translation.

def revision_plan(revision_ids):
    """What deleting these versions removes, for the confirmation page:
    their reports, the suggested fixes that proposed them, their maintainer
    decisions and the versions. Reports that proposed a later version are
    kept (moved to the version before), so they aren't counted."""

    ids = list(revision_ids)

    return [
        (
            ReviewerReport,
            ReviewerReport.objects.filter(
                Q(revision_id__in=ids, proposed_revision__isnull=True)
                | Q(revision_id__in=ids, proposed_revision_id__in=ids)
                | Q(proposed_revision_id__in=ids)
            ),
        ),
        (
            Review,
            Review.objects.filter(revision_id__in=ids),
        ),
        (
            TranslationRevision,
            TranslationRevision.objects.filter(pk__in=ids),
        ),
    ]


def first_versions(revision_ids):
    """The selected versions that are a translation's version 1."""

    return TranslationRevision.objects.filter(
        pk__in=list(revision_ids), version=1
    )


def renumbered(revision_ids):
    """{translation: [(old, new) version numbers]} that deleting these
    versions would change, for the confirmation page."""

    ids = set(revision_ids)
    rows = TranslationRevision.objects.filter(pk__in=ids).values_list(
        "translation_id", "version"
    )
    gone = {}
    for translation_id, version in rows:
        gone.setdefault(translation_id, set()).add(version)

    changes = {}
    for translation_id, versions in gone.items():
        later = TranslationRevision.objects.filter(
            translation_id=translation_id,
            version__gt=min(versions),
        ).exclude(version__in=versions).order_by("version")
        moves = [
            (r.version, r.version - sum(1 for v in versions if v < r.version))
            for r in later
        ]
        if moves:
            changes[translation_id] = moves
    return changes


@transaction.atomic
def delete_revisions(revision_ids):
    """Delete versions (never version 1) with their reports, decisions and
    the suggested fixes that proposed them, then renumber the later versions
    of each translation so they run 1, 2, 3… again.

    A report on a deleted version that proposed a later, kept version moves
    to the version before the deleted one, so that version keeps its
    suggestion. Returns {model: number deleted}.
    """

    ids = set(revision_ids)

    if first_versions(ids).exists():
        raise ValueError(
            "Version 1 can't be deleted on its own: delete the translation."
        )

    rows = list(
        TranslationRevision.objects
        .filter(pk__in=ids)
        .values_list("pk", "translation_id", "version")
    )
    translations = sorted({t for _, t, _ in rows})

    # lock the translations, as the review pages do before changing history
    list(
        Translation.objects
        .select_for_update()
        .filter(pk__in=translations)
        .order_by("pk")
        .values_list("pk", flat=True)
    )

    counts = {}

    def note(model, n):
        if n:
            counts[model] = counts.get(model, 0) + n

    for translation_id in translations:

        history = list(
            TranslationRevision.objects
            .filter(translation_id=translation_id)
            .order_by("version")
        )
        doomed = [r for r in history if r.pk in ids]
        kept = [r for r in history if r.pk not in ids]

        # a kept report on a doomed version (it proposed a kept version) moves
        # to the nearest kept version before it
        for revision in doomed:
            before = [r for r in kept if r.version < revision.version][-1]
            ReviewerReport.objects.filter(
                revision=revision,
                proposed_revision__isnull=False,
            ).exclude(
                proposed_revision_id__in=ids,
            ).update(revision=before)

        doomed_ids = [r.pk for r in doomed]
        for model, queryset in revision_plan(doomed_ids):
            note(model, queryset.count())
        run_plan(revision_plan(doomed_ids))

        # renumber: first out of the way (no clash with the unique version),
        # then down to 1, 2, 3…
        top = history[-1].version
        for revision in kept:
            if revision.version > 1:
                TranslationRevision.objects.filter(pk=revision.pk).update(
                    version=revision.version + top
                )
        for number, revision in enumerate(kept, start=1):
            if number > 1:
                TranslationRevision.objects.filter(pk=revision.pk).update(
                    version=number
                )

    return counts


@transaction.atomic
def delete_reports(report_ids):
    """Delete reviewer reports. A suggested fix goes with the version it
    proposed (see delete_revisions); other reports go on their own."""

    reports = ReviewerReport.objects.filter(pk__in=list(report_ids))

    proposed = list(
        reports
        .filter(proposed_revision__isnull=False)
        .values_list("proposed_revision_id", flat=True)
    )
    plain = list(reports.filter(proposed_revision__isnull=True).values_list("pk", flat=True))

    counts = delete_revisions(proposed) if proposed else {}

    gone = ReviewerReport.objects.filter(pk__in=plain)
    n = gone.count()
    gone.delete()
    if n:
        counts[ReviewerReport] = counts.get(ReviewerReport, 0) + n

    return counts
