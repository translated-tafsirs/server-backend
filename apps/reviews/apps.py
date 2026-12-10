"""Registers the reviews application with Django and defines its
application configuration within the backend's modular architecture.
"""

from django.apps import AppConfig


class ReviewsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.reviews"
