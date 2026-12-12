"""One view for every page: wraps the page body in the shared shell."""

from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from .pages import PAGES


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
        {**meta, "body": f"frontend/pages/{name}.html"},
        status=status,
    )
