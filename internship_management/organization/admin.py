from django.contrib import admin

# Register your models here.

from django.contrib import admin

from .models import (
    Department,
    Membership,
    Invitation,
)


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "role",
        "status",
        "invited_by",
        "accepted_at",
        "created_at",
    )

    list_filter = (
        "role",
        "status",
    )

    search_fields = (
        "email",
        "invited_by__email",
    )

    readonly_fields = (
        "token",
        "accepted_at",
        "created_at",
        "updated_at",
    )

    ordering = ("-created_at",)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "manager", "manager_since", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "department", "status", "is_primary", "joined_on", "left_on")
    list_filter = ("status", "is_primary", "department")
    search_fields = ("user__email", "user__last_name", "department__name")
