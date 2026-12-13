"""Configures Django admin management of local users, reviewer applications
and language-specific maintainer permissions.

Allows authorised administrators to appoint reviewers and maintainers
without requiring a dedicated administrative frontend.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    User,
    ReviewerProfile,
    ReviewerLanguage,
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):

    readonly_fields = UserAdmin.readonly_fields + (
        "quran_issuer",
        "quran_subject",
    )

    fieldsets = UserAdmin.fieldsets + (
        (
            "Quran ID",
            {
                "fields": (
                    "quran_issuer",
                    "quran_subject",
                )
            },
        ),
    )


class ReviewerLanguageInline(admin.TabularInline):

    model = ReviewerLanguage
    extra = 0


@admin.register(ReviewerProfile)
class ReviewerProfileAdmin(admin.ModelAdmin):

    list_display = (
        "user",
        "status",
        "created_at",
        "decided_by",
        "decided_at",
    )

    list_filter = (
        "status",
    )

    search_fields = (
        "user__username",
    )

    # decided_by / decided_at: the last approve, decline or remove on the
    # site's Reviewers tab (not changes made here)
    readonly_fields = (
        "user",
        "created_at",
        "updated_at",
        "decided_by",
        "decided_at",
    )

    inlines = [
        ReviewerLanguageInline
    ]

    # profiles are created by applying on the site; deleting one removes
    # the person's reviewer role and languages, not their account
    def has_add_permission(self, request):
        return False