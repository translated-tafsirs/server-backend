"""Configures Django admin interfaces for inspecting and managing
canonical Quranic Surah and Ayah records.
"""

from django.contrib import admin

from .models import Surah, Ayah

# Register your models here.
@admin.register(Surah)
class SurahAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "name_arabic",
        "name_english",
        "ayah_count",
    )

    search_fields = (
        "name_arabic",
        "name_english",
    )

    ordering = ("number",)


@admin.register(Ayah)
class AyahAdmin(admin.ModelAdmin):
    list_display = (
        "verse_key",
        "surah",
        "number",
        "arabic_text",
    )

    list_filter = ("surah",)

    search_fields = (
        "arabic_text",
        "surah__name_english",
    )

    list_select_related = ("surah",)
    list_per_page = 50