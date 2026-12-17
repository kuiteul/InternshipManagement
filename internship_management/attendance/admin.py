from django.contrib import admin

from .models import Attendance


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "work_date",
        "status",
        "check_in",
        "check_out",
        "method",
        "recorded_by",
    )
    list_filter = ("status", "method", "work_date")
    search_fields = ("user__last_name", "user__email")
    ordering = ("-work_date",)
