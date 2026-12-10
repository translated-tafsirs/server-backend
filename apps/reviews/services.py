from verification.service import VerificationService

from .repository import DjangoTranslationRepository


def get_verification_service() -> VerificationService:

    return VerificationService(
        repository=DjangoTranslationRepository()
    )