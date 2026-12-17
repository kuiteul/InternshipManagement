from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "type", "recipient", "created_at", "read_at")
    list_filter = ("type", "created_at")
    search_fields = ("title", "message", "recipient__last_name", "recipient__email")
