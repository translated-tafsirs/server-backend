from ninja import NinjaAPI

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