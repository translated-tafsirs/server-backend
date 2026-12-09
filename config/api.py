from ninja import NinjaAPI

from apps.quran.api import router as quran_router
from apps.tafsir.api import router as tafsir_router

api = NinjaAPI(
    title="Tafsir API",
    version="1.0.0",
    description="Quran, Tafsir and multilingual AI services.",
)

@api.get("/health", tags=["System"])
def health(request):
    return {
        "status": "ok"
    }

api.add_router("/quran", quran_router)
api.add_router("/tafsir", tafsir_router)