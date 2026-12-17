from django.contrib import admin

from .models import DailyReport
from .models import ReportFeedback


class FeedbackInline(admin.TabularInline):
    model = ReportFeedback
    extra = 0
    fields = ("author", "kind", "message", "given_at")


@admin.register(DailyReport)
class DailyReportAdmin(admin.ModelAdmin):
    list_display = ("author", "recipient", "report_date", "status", "task", "project")
    list_filter = ("status", "report_date")
    inlines = [FeedbackInline]
