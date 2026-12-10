from ninja import Router

from .models import (
    Translation,
    TranslationRevision,
    Review,
)

router = Router(tags=["Reviews"])


@router.get("/health")
def review_health(request):

    return {
        "status": "ok",
        "translations": Translation.objects.count(),
        "revisions": TranslationRevision.objects.count(),
        "reviews": Review.objects.count(),
    }