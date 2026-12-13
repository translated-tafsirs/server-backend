"""Django admin for translations and their review history.

Review history is changed through the workflow services on the review
pages, so these pages are read-only. What the admin can do is delete:

- a translation, with its revisions, reports and decisions, singly or in
  bulk (filter by tafsir and language, select all, delete);
- a single reviewer report;
- a single maintainer decision, which puts its revision back to pending.
"""

from django.contrib import admin
from django.utils import timezone
from django.db.models import OuterRef, Subquery
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from .admin_tools import (
    CascadeDeleteMixin,
    ReadOnlyAdmin,
    ReadOnlyInline,
)
from .deletion import delete_decisions, translation_plan
from .models import (
    TranslationRelease,
    Review,
    ReviewerReport,
    Translation,
    TranslationRevision,
)


def admin_link(obj, label=None):
    meta = obj._meta
    url = reverse(
        f"admin:{meta.app_label}_{meta.model_name}_change",
        args=[obj.pk],
    )
    return format_html('<a href="{}">{}</a>', url, label or obj)


class LatestStatusFilter(admin.SimpleListFilter):

    title = "status of newest version"
    parameter_name = "latest_status"

    def lookups(self, request, model_admin):
        return [
            ("pending", "Waiting for review"),
            ("approved", "Approved"),
            ("rejected", "Sent back"),
        ]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(latest_status=self.value())
        return queryset


class EditedFilter(admin.SimpleListFilter):

    title = "edited by a person"
    parameter_name = "edited"

    def lookups(self, request, model_admin):
        return [
            ("no", "No, still the AI draft"),
            ("yes", "Yes, a fix was proposed"),
        ]

    def queryset(self, request, queryset):
        if self.value() == "no":
            return queryset.filter(latest_version=1)
        if self.value() == "yes":
            return queryset.filter(latest_version__gt=1)
        return queryset


class RevisionInline(ReadOnlyInline):

    model = TranslationRevision
    fields = (
        "version",
        "status",
        "author",
        "created_at",
        "amendment_reason",
        "text",
    )
    readonly_fields = fields
    ordering = ("version",)


@admin.register(Translation)
class TranslationAdmin(CascadeDeleteMixin, ReadOnlyAdmin):

    list_display = (
        "segment_key",
        "tafsir",
        "passage",
        "language",
        "latest_version",
        "latest_status",
        "updated",
    )
    list_filter = (
        "language",
        ("segment__entry__source", admin.RelatedOnlyFieldListFilter),
        LatestStatusFilter,
        EditedFilter,
    )
    search_fields = (
        "segment__segment_id",
        "segment__entry__group_key",
        "segment__entry__source__name",
    )
    list_select_related = (
        "segment",
        "segment__entry",
        "segment__entry__source",
    )
    list_per_page = 100
    fields = (
        "segment_key",
        "tafsir",
        "passage",
        "language",
        "reports",
        "decisions",
    )
    readonly_fields = fields
    inlines = [RevisionInline]

    def delete_plan(self, ids):
        return translation_plan(ids)

    def get_queryset(self, request):

        latest = (
            TranslationRevision.objects
            .filter(translation_id=OuterRef("pk"))
            .order_by("-version")
        )

        return super().get_queryset(request).annotate(
            latest_version=Subquery(latest.values("version")[:1]),
            latest_status=Subquery(latest.values("status")[:1]),
            updated=Subquery(latest.values("created_at")[:1]),
        )

    @admin.display(description="segment", ordering="segment__segment_id")
    def segment_key(self, obj):
        return obj.segment.segment_id

    @admin.display(description="tafsir", ordering="segment__entry__source__name")
    def tafsir(self, obj):
        return obj.segment.entry.source.name

    @admin.display(description="passage", ordering="segment__entry__group_key")
    def passage(self, obj):
        return obj.segment.entry.group_key

    @admin.display(description="newest version", ordering="latest_version")
    def latest_version(self, obj):
        return obj.latest_version

    @admin.display(description="status", ordering="latest_status")
    def latest_status(self, obj):
        return obj.latest_status

    @admin.display(description="newest version added", ordering="updated")
    def updated(self, obj):
        return obj.updated

    @admin.display(description="reports")
    def reports(self, obj):
        rows = (
            ReviewerReport.objects
            .filter(revision__translation=obj)
            .select_related("revision")
            .order_by("created_at")
        )
        return format_html_join(
            "", "<div>{}</div>",
            ((admin_link(r),) for r in rows),
        ) or "None"

    @admin.display(description="maintainer decisions")
    def decisions(self, obj):
        rows = (
            Review.objects
            .filter(revision__translation=obj)
            .order_by("created_at")
        )
        return format_html_join(
            "", "<div>{}</div>",
            ((admin_link(r),) for r in rows),
        ) or "None"


@admin.register(TranslationRevision)
class TranslationRevisionAdmin(ReadOnlyAdmin):

    list_display = (
        "translation",
        "version",
        "status",
        "author",
        "created_at",
    )
    list_filter = ("status", "translation__language")
    search_fields = (
        "translation__segment__segment_id",
        "text",
    )
    list_select_related = ("translation", "translation__segment", "author")
    readonly_fields = (
        "translation",
        "version",
        "status",
        "author",
        "created_at",
        "amendment_reason",
        "text",
        "qa_report",
    )
    fields = readonly_fields

    # a revision goes with its translation: delete the translation instead
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReviewerReport)
class ReviewerReportAdmin(ReadOnlyAdmin):

    list_display = (
        "__str__",
        "kind",
        "status",
        "reviewer",
        "created_at",
        "resolved_at",
    )
    list_filter = (
        "kind",
        "status",
        "revision__translation__language",
    )
    search_fields = (
        "description",
        "revision__translation__segment__segment_id",
    )
    list_select_related = ("revision", "reviewer", "resolved_by")
    readonly_fields = (
        "translation_link",
        "revision",
        "proposed_revision",
        "kind",
        "status",
        "reviewer",
        "description",
        "created_at",
        "resolved_by",
        "resolution_comment",
        "resolved_at",
    )
    fields = readonly_fields

    @admin.display(description="translation")
    def translation_link(self, obj):
        return admin_link(obj.revision.translation)


@admin.register(Review)
class ReviewAdmin(ReadOnlyAdmin):

    list_display = (
        "__str__",
        "decision",
        "reviewer",
        "created_at",
    )
    list_filter = ("decision", "revision__translation__language")
    search_fields = (
        "comment",
        "revision__translation__segment__segment_id",
    )
    list_select_related = ("revision", "reviewer")
    readonly_fields = (
        "translation_link",
        "revision",
        "decision",
        "reviewer",
        "comment",
        "created_at",
    )
    fields = readonly_fields

    @admin.display(description="translation")
    def translation_link(self, obj):
        return admin_link(obj.revision.translation)

    # deleting a decision undoes it: its revision is pending again
    def delete_model(self, request, obj):
        delete_decisions([obj.pk])

    def delete_queryset(self, request, queryset):
        delete_decisions(queryset.values_list("pk", flat=True))


@admin.register(TranslationRelease)
class TranslationReleaseAdmin(admin.ModelAdmin):
    """Show one tafsir in one language to readers before every passage is
    checked, or hide it again. Maintainers can do the same from the website's
    Releases page. Passages a maintainer approved are public either way."""

    list_display = ("source", "language", "released", "changed_by", "changed_at")
    list_filter = ("released", "language", "source")
    search_fields = ("source__name", "source__slug", "language")
    readonly_fields = ("changed_by", "changed_at")
    fields = ("source", "language", "released", "note", "changed_by", "changed_at")
    actions = ("release", "withdraw")

    def save_model(self, request, obj, form, change):
        obj.changed_by = request.user
        obj.changed_at = timezone.now()
        super().save_model(request, obj, form, change)

    def _set(self, request, queryset, released):
        count = queryset.update(
            released=released,
            changed_by=request.user,
            changed_at=timezone.now(),
        )
        verb = "Released" if released else "Withdrew"
        self.message_user(request, f"{verb} {count} translation(s).")

    @admin.action(description="Release to readers")
    def release(self, request, queryset):
        self._set(request, queryset, True)

    @admin.action(description="Withdraw from readers")
    def withdraw(self, request, queryset):
        self._set(request, queryset, False)
