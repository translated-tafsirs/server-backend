"""Admin helpers shared by the review and tafsir admin pages."""

from django.contrib import admin, messages

from .deletion import count_plan, run_plan


# how many records the confirmation page names before summarising the rest
LISTED = 50


class CascadeDeleteMixin:
    """Deletes a record with everything under it, after the admin's usual
    confirmation page.

    Subclasses define delete_plan(ids). The confirmation page shows a count
    for every kind of record that goes, and lists the selected records.
    """

    def delete_plan(self, ids):
        raise NotImplementedError

    def get_deleted_objects(self, objs, request):

        objs = list(objs)
        counts = count_plan(self.delete_plan([o.pk for o in objs]))

        listed = [str(o) for o in objs[:LISTED]]
        if len(objs) > LISTED:
            listed.append(f"… and {len(objs) - LISTED} more")

        model_count = {
            model._meta.verbose_name_plural: n
            for model, n in counts.items()
        }

        perms_needed = {
            model._meta.verbose_name
            for model in counts
            if not request.user.has_perm(
                f"{model._meta.app_label}.delete_{model._meta.model_name}"
            )
        }

        return listed, model_count, perms_needed, []

    def delete_model(self, request, obj):
        run_plan(self.delete_plan([obj.pk]))

    def delete_queryset(self, request, queryset):

        counts = run_plan(
            self.delete_plan(queryset.values_list("pk", flat=True))
        )

        summary = ", ".join(
            f"{n} {model._meta.verbose_name_plural if n != 1 else model._meta.verbose_name}"
            for model, n in counts.items()
        )
        if summary:
            self.message_user(request, f"Deleted {summary}.", messages.SUCCESS)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Visible in the admin, but changed only through the review pages."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class ReadOnlyInline(admin.TabularInline):

    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False
