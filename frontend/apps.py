"""Serves the Translated Tafsirs website (HTML, CSS and JS) from Django,
on the same origin as the API so the Quran ID session cookie just works.
"""

from django.apps import AppConfig


class FrontendConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "frontend"
    verbose_name = "Website"
