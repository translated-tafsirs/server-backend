"""Lets maintainers release a whole translation (one tafsir in one language)
to readers, or withdraw it, without checking every passage first.

See ``visibility.py`` for what readers see as a result.
"""

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.accounts.authentication import display_name
from apps.accounts.models import ReviewerLanguage, ReviewerStatus
from apps.tafsir.models import TafsirSource

from verification.errors import NotFound
from verification.languages import normalize_language

from .models import ReportStatus, Translation, TranslationRelease
from .permissions import require_maintainer


def maintained_languages(user):
    """The languages this user can decide on (and so release)."""

    if not user.is_authenticated or not user.is_active:
        return []

    return list(
        ReviewerLanguage.objects
        .filter(
            profile__user_id=user.pk,
            profile__status=ReviewerStatus.APPROVED,
            can_decide=True,
        )
        .order_by("language")
        .values_list("language", flat=True)
    )


def serialize_release(source, language, counts, release):
    return {
        "source": source.slug,
        "source_name": source.name,
        "language": language,
        "passages": counts.get("passages", 0),
        "approved": counts.get("approved", 0),
        "open_reports": counts.get("open_reports", 0),
        "released": bool(release and release.released),
        "changed_at": release.changed_at if release else None,
        "changed_by": (
            display_name(release.changed_by) or release.changed_by.username
            if release and release.changed_by else None
        ),
        "note": release.note if release else "",
    }


def _counts(filters):
    return (
        Translation.objects
        .filter(**filters)
        .values("segment__entry__source_id", "language")
        .annotate(
            passages=Count("pk", distinct=True),
            approved=Count(
                "pk",
                filter=Q(revisions__status="approved"),
                distinct=True,
            ),
            open_reports=Count(
                "revisions__reviewer_reports",
                filter=Q(
                    revisions__reviewer_reports__status=ReportStatus.OPEN
                ),
                distinct=True,
            ),
        )
    )


def release_list(user):
    """One row per tafsir and language that has translations, in the
    languages this user maintains."""

    languages = maintained_languages(user)

    rows = list(_counts({"language__in": languages}))

    sources = TafsirSource.objects.in_bulk(
        {row["segment__entry__source_id"] for row in rows}
    )

    releases = {
        (release.source_id, release.language): release
        for release in TranslationRelease.objects
        .select_related("changed_by")
        .filter(language__in=languages)
    }

    result = [
        serialize_release(
            sources[row["segment__entry__source_id"]],
            row["language"],
            row,
            releases.get((row["segment__entry__source_id"], row["language"])),
        )
        for row in rows
    ]

    return sorted(result, key=lambda r: (r["language"], r["source_name"]))


@transaction.atomic
def set_release(user, source_slug, language, released, note=""):
    """Release or withdraw one tafsir in one language. Maintainers of that
    language only."""

    language = normalize_language(language)

    require_maintainer(user, language)

    source = TafsirSource.objects.filter(slug=source_slug).first()

    if source is None:
        raise NotFound("Tafsir not found.")

    release, _ = TranslationRelease.objects.select_for_update().update_or_create(
        source=source,
        language=language,
        defaults={
            "released": released,
            "changed_by": user,
            "changed_at": timezone.now(),
            "note": note,
        },
    )

    counts = next(
        iter(_counts({"segment__entry__source": source, "language": language})),
        {},
    )

    return serialize_release(source, language, counts, release)
