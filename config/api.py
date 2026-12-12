"""Defines the root Django Ninja API and registers the Quran, Tafsir,
accounts, public translation and protected review routers.

Also provides application health and database readiness endpoints.
"""

import logging

from ninja import NinjaAPI, Schema, Status
from django.db import connection, DatabaseError

from apps.quran.api import router as quran_router
from apps.tafsir.api import router as tafsir_router
from apps.reviews.api import router as reviews_router
from apps.accounts.api import router as accounts_router
from apps.content.api import (
    content_router,
    languages_router,
)

from apps.reviews.public_api import (
    router as public_translations_router
)

logger = logging.getLogger(__name__)

api = NinjaAPI(
    title="Tafsir API",
    version="1.0.0",
    description="Quran, Tafsir and multilingual AI services.",
)

class ReadinessSchema(Schema):
    status: str 
    database: str 

@api.get("/health", tags=["System"])
def health(request):
    return {
        "status": "ok"
    }

@api.get(
    "/ready",
    tags=["System"],
    response={
        200: ReadinessSchema,
        503: ReadinessSchema,
    },
)
def readiness(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")

    except DatabaseError:
        logger.exception("Database readiness check failed")

        return Status(503, {
            "status": "unavailable",
            "database": "disconnected",
        })

    return {
        "status": "ok",
        "database": "connected",
    }


api.add_router("/quran", quran_router)
api.add_router("/tafsir", tafsir_router)
api.add_router("/reviews", reviews_router)
api.add_router("/accounts", accounts_router)

api.add_router(
    "/translations",
    public_translations_router,
)

api.add_router("/languages", languages_router)
api.add_router("/content", content_router)
