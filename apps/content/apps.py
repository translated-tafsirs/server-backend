"""Registers the Content application: supported languages and Quran text
and ayah translations from the Quran Foundation Content API.
"""

from django.apps import AppConfig


class ContentConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.content"
    verbose_name = "Content"
