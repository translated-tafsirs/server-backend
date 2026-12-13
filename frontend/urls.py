from django.templatetags.static import static
from django.urls import path
from django.views.generic.base import RedirectView

from . import views

urlpatterns = [
    path("", views.page, name="home"),
    # Browsers and other tools ask for /favicon.ico without reading the page's <link> tags.
    path(
        "favicon.ico",
        RedirectView.as_view(url=static("frontend/icons/favicon.ico"), permanent=True),
    ),
    path("<slug:name>.html", views.page, name="page"),
]
