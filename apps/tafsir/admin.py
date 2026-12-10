"""Configures Django admin access to Tafsir sources, entries and their
relationships with Quranic Ayahs for administrative corpus inspection.
"""

from django.contrib import admin

from .models import(
    TafsirSource,
    TafsirEntry,
    TafsirEntryAyah,
)

# Register your models here.
@admin.register(TafsirSource)
class TafsirSourceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "author",
        "language",
    )

    list_filter = ("language",)
    search_fields = ("name", "author", "slug")

    prepopulated_fields = {
        "slug": ("name",),
    }


class TafsirEntryAyahInline(admin.TabularInline):
    model = TafsirEntryAyah
    autocomplete_fields = ("ayah",)
    extra = 0


@admin.register(TafsirEntry)
class TafsirEntryAdmin(admin.ModelAdmin):
    list_display = (
        "source",
        "group_key",
        "created_at",
        "updated_at",
    )

    list_filter = ("source",)

    search_fields = (
        "group_key",
        "source_arabic",
        "source__name",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    list_select_related = ("source",)
    inlines = [TafsirEntryAyahInline]
    list_per_page = 50