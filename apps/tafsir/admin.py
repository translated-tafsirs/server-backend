"""Configures Django admin access to Tafsir sources, entries and their
relationships with Quranic Ayahs for administrative corpus inspection.

Deleting a source or an entry also deletes everything under it (entries,
segments and their translations with all review history), after the
admin's confirmation page lists how many of each will go.
"""

from django.contrib import admin

from apps.reviews.admin_tools import (
    CascadeDeleteMixin,
    ReadOnlyAdmin,
    ReadOnlyInline,
)
from apps.reviews.deletion import entry_plan, source_plan

from .models import(
    TafsirSource,
    TafsirEntry,
    TafsirEntryAyah,
    TafsirSegment,
)

# Register your models here.
@admin.register(TafsirSource)
class TafsirSourceAdmin(CascadeDeleteMixin, admin.ModelAdmin):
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

    def delete_plan(self, ids):
        return source_plan(ids)


class TafsirEntryAyahInline(admin.TabularInline):
    model = TafsirEntryAyah
    autocomplete_fields = ("ayah",)
    extra = 0


class TafsirSegmentInline(ReadOnlyInline):
    model = TafsirSegment
    fields = ("segment_id", "segment_order", "segment_kind")
    readonly_fields = fields


@admin.register(TafsirEntry)
class TafsirEntryAdmin(CascadeDeleteMixin, admin.ModelAdmin):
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
    inlines = [TafsirEntryAyahInline, TafsirSegmentInline]
    list_per_page = 50

    def delete_plan(self, ids):
        return entry_plan(ids)


@admin.register(TafsirSegment)
class TafsirSegmentAdmin(ReadOnlyAdmin):
    list_display = (
        "segment_id",
        "entry",
        "segment_order",
        "segment_kind",
        "created_at",
    )
    list_filter = ("entry__source", "segment_kind")
    search_fields = ("segment_id", "source_arabic")
    list_select_related = ("entry", "entry__source")
    readonly_fields = (
        "segment_id",
        "entry",
        "segment_order",
        "segment_kind",
        "source_arabic",
        "created_at",
    )
    fields = readonly_fields

    # a segment goes with its entry: delete the entry instead
    def has_delete_permission(self, request, obj=None):
        return False