"""Provides the Django-specific factory for VerificationService.

Injects DjangoTranslationRepository into the existing review-layer service
so that its domain operations persist through the Django ORM rather than
standalone JSON storage.
"""

from verification.service import VerificationService

from .repository import DjangoTranslationRepository


def get_verification_service() -> VerificationService:

    return VerificationService(
        repository=DjangoTranslationRepository()
    )