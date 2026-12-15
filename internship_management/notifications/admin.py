from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "notification_type",
        "intern",
        "supervisor",
        "is_read",
        "created_at",
    )

    list_filter = (
        "notification_type",
        "is_read",
        "created_at",
    )

    search_fields = (
        "title",
        "message",
        "intern__last_name",
        "intern__email",
        "supervisor__last_name",
        "supervisor__email",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )