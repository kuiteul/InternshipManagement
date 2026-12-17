from django.contrib import admin

from .models import Assignment
from .models import AssignmentSubmission
from .models import Document
from .models import Enrollment
from .models import Group
from .models import Module
from .models import Speciality
from .models import Supervision
from .models import TrainingProgram


@admin.register(Speciality)
class SpecialityAdmin(admin.ModelAdmin):
    list_display = ("name", "department", "is_active")
    list_filter = ("department", "is_active")
    search_fields = ("name",)


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "speciality", "created_on", "is_active")
    list_filter = ("speciality", "is_active")
    search_fields = ("name",)


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("intern", "group", "enrolled_on", "left_on", "status")
    list_filter = ("status", "group")


@admin.register(Supervision)
class SupervisionAdmin(admin.ModelAdmin):
    list_display = ("supervisor", "group", "start_date", "end_date", "is_active")
    list_filter = ("is_active",)


class ModuleInline(admin.TabularInline):
    model = Module
    extra = 0
    fields = ("position", "title", "status")


@admin.register(TrainingProgram)
class TrainingProgramAdmin(admin.ModelAdmin):
    list_display = ("title", "group", "designer", "start_date", "end_date", "status")
    list_filter = ("status",)
    search_fields = ("title",)
    inlines = [ModuleInline]


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "module", "status", "published_at")
    list_filter = ("status",)


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("title", "module", "due_date", "status")
    list_filter = ("status",)


@admin.register(AssignmentSubmission)
class AssignmentSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "assignment",
        "intern",
        "status",
        "submitted_at",
        "reviewed_by",
        "sticker",
    )
    list_filter = ("status", "sticker")
