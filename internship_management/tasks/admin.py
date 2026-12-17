from django.contrib import admin

from .models import DeadlineProposal
from .models import ReopenRequest
from .models import Task
from .models import TaskAssignment
from .models import TaskEvent
from .models import TaskSubmission


class AssignmentInline(admin.TabularInline):
    model = TaskAssignment
    fk_name = "task"
    extra = 0
    fields = (
        "assignee",
        "assigned_by",
        "assigned_at",
        "is_current",
        "ended_at",
        "end_reason",
    )


class EventInline(admin.TabularInline):
    model = TaskEvent
    extra = 0
    can_delete = False
    readonly_fields = (
        "actor",
        "event_type",
        "description",
        "progress_percent",
        "occurred_at",
    )


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "project",
        "department",
        "status",
        "progress_percent",
        "confirmed_deadline",
    )
    list_filter = ("status",)
    search_fields = ("title",)
    inlines = [AssignmentInline, EventInline]


admin.site.register(DeadlineProposal)
admin.site.register(TaskSubmission)
admin.site.register(ReopenRequest)
