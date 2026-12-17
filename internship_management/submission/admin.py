from django.contrib import admin

from .models import AssignmentSubmission


@admin.register(AssignmentSubmission)
class AssignmentSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "intern",
        "assignment",
        "status",
        "submitted_at",
        "created_at",
    )
    list_filter = ("status", "submitted_at")
    search_fields = (
        "intern__last_name",
        "intern__email",
        "assignment__title",
    )
    readonly_fields = ("created_at", "updated_at")
