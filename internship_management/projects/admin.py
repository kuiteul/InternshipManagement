from django.contrib import admin

from .models import Participation
from .models import Project
from .models import ProjectDepartment


class ProjectDepartmentInline(admin.TabularInline):
    model = ProjectDepartment
    extra = 0


class ParticipationInline(admin.TabularInline):
    model = Participation
    fk_name = "project"
    extra = 0
    fields = ("user", "project_role", "joined_on", "left_on")


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "status",
        "priority",
        "coordinator",
        "start_date",
        "target_end_date",
    )
    list_filter = ("status", "priority")
    search_fields = ("title",)
    inlines = [ProjectDepartmentInline, ParticipationInline]
