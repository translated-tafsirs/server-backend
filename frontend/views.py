"""One view for every page: wraps the page body in the shared shell."""

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from django.conf import settings

from .pages import PAGES
from .video import youtube_id


@require_GET
@ensure_csrf_cookie  # the site's JS sends this token on POST requests
def page(request, name="index"):
    meta = PAGES.get(name)
    status = 200

    if meta is None:
        name, meta, status = "not-found", PAGES["not-found"], 404

    return render(
        request,
        "frontend/base.html",
        {
            **meta,
            "body": f"frontend/pages/{name}.html",
            "video_id": youtube_id(settings.ABOUT_VIDEO_URL) if name == "about" else None,
        },
        status=status,
    )


def not_found(request, exception=None):
    """Every unknown address (Django's handler404, so only with DEBUG off).

    The API answers in JSON, as the site's scripts expect. Everything else gets
    the designed 404 page. It may be shown at a nested address like /a/b/, so it
    sets <base href="/"> to keep the site's relative links working.
    """

    if request.path.startswith("/api/"):
        return JsonResponse({"detail": "Not Found"}, status=404)

    meta = PAGES["not-found"]
    return render(
        request,
        "frontend/base.html",
        {**meta, "body": "frontend/pages/not-found.html", "base_href": "/"},
        status=404,
    )

