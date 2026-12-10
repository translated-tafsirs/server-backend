"""Registers the Tafsir application and its configuration with Django.
"""

from django.apps import AppConfig


class TafsirConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.tafsir'
