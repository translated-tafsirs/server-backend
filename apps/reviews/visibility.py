"""Decides which translated passages readers can see.

A passage is public when a maintainer has released its whole translation
(one tafsir in one language, see ``TranslationRelease``) or when a
maintainer has approved that passage. Everything else stays hidden from
readers until then.

Reviewers and maintainers still see every passage in the languages they
review, so the review pages keep working.
"""

from django.db.models import Exists, OuterRef, Q

from .models import TranslationRelease, TranslationRevision
from .permissions import can_review


def _released():
    return TranslationRelease.objects.filter(
        source_id=OuterRef("segment__entry__source_id"),
        language=OuterRef("language"),
        released=True,
    )


def _approved():
    return TranslationRevision.objects.filter(
        translation_id=OuterRef("pk"),
        status="approved",
    )


def public_q():
    """A filter on ``Translation`` querysets: the passages readers can see."""

    return Q(Exists(_released())) | Q(Exists(_approved()))


def visible_to_readers(translations):
    return translations.filter(public_q())


def is_public(translation):
    return visible_to_readers(
        type(translation).objects.filter(pk=translation.pk)
    ).exists()


def sees_hidden(user, language):
    """Reviewers and maintainers of a language see its hidden passages."""

    return can_review(user, language)
