"""Intern training (kept on top of OWMP): specialities, groups, programs, assignments.

Tables and rules follow owmp_mpd.sql: specialities belong to a department,
an intern has at most one active enrollment, a supervisor is active at most
once per group, and each intern hands in one submission per assignment.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel
from internship_management.discussions.models import validate_upload
from utils.enum import AssignmentStatus
from utils.enum import DocumentStatus
from utils.enum import EnrollmentStatus
from utils.enum import FeedbackSticker
from utils.enum import ModuleStatus
from utils.enum import RoleCode
from utils.enum import SubmissionStatus
from utils.enum import TrainingProgramStatus
from utils.slug import SlugFunctions

NOT_DELETED = Q(is_deleted=False)


def training_file_path(instance, filename) -> str:
    folder = instance.__class__.__name__.lower()
    return f"training/{folder}/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Speciality(BaseModel):
    department = models.ForeignKey(
        "organization.Department",
        on_delete=models.PROTECT,
        related_name="specialities",
        verbose_name=_("department"),
    )
    name = models.CharField(_("name"), max_length=150)
    slug = models.SlugField(_("slug"), max_length=150, editable=False)
    description = models.TextField(_("description"), blank=True, default="")
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        db_table = "specialities"
        verbose_name = _("speciality")
        verbose_name_plural = _("specialities")
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["name"],
                condition=NOT_DELETED,
                name="specialities_name_uniq",
            ),
            models.UniqueConstraint(
                fields=["slug"],
                condition=NOT_DELETED,
                name="specialities_slug_uniq",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = SlugFunctions.generate_unique_slug(self, self.name)
        super().save(*args, **kwargs)


class Group(BaseModel):
    speciality = models.ForeignKey(
        Speciality,
        on_delete=models.PROTECT,
        related_name="groups",
        verbose_name=_("speciality"),
    )
    name = models.CharField(_("name"), max_length=150)
    description = models.TextField(_("description"), blank=True, default="")
    created_on = models.DateField(_("created on"), default=timezone.localdate)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        db_table = "groups"
        verbose_name = _("group")
        verbose_name_plural = _("groups")
        ordering = ["speciality__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["speciality", "name"],
                condition=NOT_DELETED,
                name="groups_name_per_speciality",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.speciality} · {self.name}"

    def get_absolute_url(self) -> str:
        return reverse("training:group_detail", args=[self.pk])

    @property
    def department(self):
        return self.speciality.department

    def active_enrollments(self):
        return self.enrollments.filter(status=EnrollmentStatus.ACTIVE).select_related(
            "intern",
        )

    def active_supervisions(self):
        return self.supervisions.filter(is_active=True).select_related("supervisor")

    def is_supervised_by(self, user) -> bool:
        return self.supervisions.filter(supervisor=user, is_active=True).exists()

    def enroll(self, intern, by) -> Enrollment:
        if not self.is_active:
            raise ValidationError(_("This group is closed."))
        if intern.role.code != RoleCode.INTERN:
            raise ValidationError(_("Only interns can be enrolled in a group."))
        if Enrollment.objects.filter(
            intern=intern,
            status=EnrollmentStatus.ACTIVE,
        ).exists():
            raise ValidationError(
                _("This intern is already enrolled in an active group."),
            )
        return Enrollment.objects.create(
            intern=intern,
            group=self,
            created_by=by,
            updated_by=by,
        )

    def add_supervisor(self, supervisor, by) -> Supervision:
        if not supervisor.has_access("training.supervise", department=self.department):
            raise ValidationError(
                _("This person cannot supervise interns in this department."),
            )
        if self.is_supervised_by(supervisor):
            raise ValidationError(_("This person already supervises the group."))
        return Supervision.objects.create(
            supervisor=supervisor,
            group=self,
            created_by=by,
            updated_by=by,
        )


class Enrollment(BaseModel):
    intern = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="enrollments",
        verbose_name=_("intern"),
    )
    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="enrollments",
        verbose_name=_("group"),
    )
    enrolled_on = models.DateField(_("enrolled on"), default=timezone.localdate)
    left_on = models.DateField(_("left on"), null=True, blank=True)
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=EnrollmentStatus.choices,
        default=EnrollmentStatus.ACTIVE,
    )

    class Meta:
        db_table = "enrollments"
        verbose_name = _("enrollment")
        verbose_name_plural = _("enrollments")
        ordering = ["-enrolled_on"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status=EnrollmentStatus.ACTIVE, left_on__isnull=True)
                | (~Q(status=EnrollmentStatus.ACTIVE) & Q(left_on__isnull=False)),
                name="enrollments_check_1",
            ),
            models.UniqueConstraint(
                fields=["intern"],
                condition=Q(status=EnrollmentStatus.ACTIVE, is_deleted=False),
                name="enrollments_one_active_per_intern",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.intern} · {self.group}"

    @property
    def is_active(self) -> bool:
        return self.status == EnrollmentStatus.ACTIVE

    def end(self, status, by) -> None:
        if not self.is_active:
            raise ValidationError(_("This enrollment has already ended."))
        if status not in (EnrollmentStatus.COMPLETED, EnrollmentStatus.WITHDRAWN):
            raise ValidationError(_("Choose completed or withdrawn."))
        self.status = status
        self.left_on = timezone.localdate()
        self.updated_by = by
        self.save(update_fields=["status", "left_on", "updated_by", "updated_at"])


class Supervision(BaseModel):
    supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="supervisions",
        verbose_name=_("supervisor"),
    )
    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="supervisions",
        verbose_name=_("group"),
    )
    start_date = models.DateField(_("start date"), default=timezone.localdate)
    end_date = models.DateField(_("end date"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        db_table = "supervisions"
        verbose_name = _("supervision")
        verbose_name_plural = _("supervisions")
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__isnull=True)
                | Q(end_date__gte=models.F("start_date")),
                name="supervisions_check_1",
            ),
            models.UniqueConstraint(
                fields=["supervisor", "group"],
                condition=Q(is_active=True, is_deleted=False),
                name="supervisions_one_active",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.supervisor} · {self.group}"

    def end(self, by) -> None:
        self.is_active = False
        self.end_date = timezone.localdate()
        self.updated_by = by
        self.save(update_fields=["is_active", "end_date", "updated_by", "updated_at"])


class TrainingProgram(BaseModel):
    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="programs",
        verbose_name=_("group"),
    )
    designer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="designed_programs",
        verbose_name=_("designer"),
    )
    title = models.CharField(_("title"), max_length=200)
    slug = models.SlugField(_("slug"), max_length=150, editable=False)
    description = models.TextField(_("description"), blank=True, default="")
    start_date = models.DateField(_("start date"))
    end_date = models.DateField(_("end date"))
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=TrainingProgramStatus.choices,
        default=TrainingProgramStatus.DRAFT,
    )
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)

    class Meta:
        db_table = "training_programs"
        verbose_name = _("training program")
        verbose_name_plural = _("training programs")
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=models.F("start_date")),
                name="training_programs_check_1",
            ),
            models.UniqueConstraint(
                fields=["slug"],
                condition=NOT_DELETED,
                name="training_programs_slug_uniq",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("training:program_detail", args=[self.pk])

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = SlugFunctions.generate_unique_slug(self, self.title)
        super().save(*args, **kwargs)

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError(
                {"end_date": _("The end date must come after the start date.")},
            )

    @property
    def is_visible_to_interns(self) -> bool:
        return self.status != TrainingProgramStatus.DRAFT

    def set_status(self, status, by) -> None:
        allowed = {
            TrainingProgramStatus.DRAFT: {TrainingProgramStatus.ACTIVE},
            TrainingProgramStatus.ACTIVE: {TrainingProgramStatus.COMPLETED},
            TrainingProgramStatus.COMPLETED: set(),
        }
        if status not in allowed[self.status]:
            raise ValidationError(_("This status change is not allowed."))
        self.status = status
        if status == TrainingProgramStatus.ACTIVE:
            self.published_at = timezone.now()
        self.updated_by = by
        self.save(update_fields=["status", "published_at", "updated_by", "updated_at"])

    def next_position(self) -> int:
        last = self.modules.aggregate(models.Max("position"))["position__max"]
        return 0 if last is None else last + 1


class Module(BaseModel):
    program = models.ForeignKey(
        TrainingProgram,
        on_delete=models.CASCADE,
        related_name="modules",
        verbose_name=_("training program"),
    )
    title = models.CharField(_("title"), max_length=200)
    description = models.TextField(_("description"), blank=True, default="")
    position = models.PositiveIntegerField(_("position"), default=0)
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=ModuleStatus.choices,
        default=ModuleStatus.DRAFT,
    )

    class Meta:
        db_table = "modules"
        verbose_name = _("module")
        verbose_name_plural = _("modules")
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["program", "position"],
                condition=NOT_DELETED,
                name="modules_position_per_program",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return f"{self.program.get_absolute_url()}#module-{self.pk}"

    def publish(self, by) -> None:
        self.status = ModuleStatus.PUBLISHED
        self.updated_by = by
        self.save(update_fields=["status", "updated_by", "updated_at"])


class Document(BaseModel):
    module = models.ForeignKey(
        Module,
        on_delete=models.CASCADE,
        related_name="documents",
        verbose_name=_("module"),
    )
    title = models.CharField(_("title"), max_length=200)
    content = models.TextField(_("content"), blank=True, default="")
    file = models.FileField(
        _("file"),
        upload_to=training_file_path,
        max_length=255,
        blank=True,
        default="",
        validators=[validate_upload],
    )
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=DocumentStatus.choices,
        default=DocumentStatus.DRAFT,
    )
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)

    class Meta:
        db_table = "documents"
        verbose_name = _("document")
        verbose_name_plural = _("documents")
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(content="") | ~Q(file=""),
                name="documents_check_1",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def clean(self):
        if not self.content and not self.file:
            raise ValidationError(_("Write some content or attach a file."))

    def publish(self, by) -> None:
        self.status = DocumentStatus.PUBLISHED
        self.published_at = timezone.now()
        self.updated_by = by
        self.save(update_fields=["status", "published_at", "updated_by", "updated_at"])


class Assignment(BaseModel):
    module = models.ForeignKey(
        Module,
        on_delete=models.CASCADE,
        related_name="assignments",
        verbose_name=_("module"),
    )
    title = models.CharField(_("title"), max_length=200)
    slug = models.SlugField(_("slug"), max_length=150, editable=False)
    instructions = models.TextField(_("instructions"))
    file = models.FileField(
        _("file"),
        upload_to=training_file_path,
        max_length=255,
        blank=True,
        default="",
        validators=[validate_upload],
    )
    due_date = models.DateTimeField(_("due date"), null=True, blank=True)
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=AssignmentStatus.choices,
        default=AssignmentStatus.DRAFT,
    )
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)

    class Meta:
        db_table = "assignments"
        verbose_name = _("assignment")
        verbose_name_plural = _("assignments")
        ordering = ["due_date", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["slug"],
                condition=NOT_DELETED,
                name="assignments_slug_uniq",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("training:assignment_detail", args=[self.pk])

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = SlugFunctions.generate_unique_slug(self, self.title)
        super().save(*args, **kwargs)

    @property
    def program(self):
        return self.module.program

    @property
    def is_open(self) -> bool:
        return self.status == AssignmentStatus.PUBLISHED

    @property
    def is_late(self) -> bool:
        return bool(self.due_date and timezone.now() > self.due_date)

    def set_status(self, status, by) -> None:
        allowed = {
            AssignmentStatus.DRAFT: {AssignmentStatus.PUBLISHED},
            AssignmentStatus.PUBLISHED: {AssignmentStatus.CLOSED},
            AssignmentStatus.CLOSED: {AssignmentStatus.PUBLISHED},
        }
        if status not in allowed[self.status]:
            raise ValidationError(_("This status change is not allowed."))
        self.status = status
        if status == AssignmentStatus.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
        self.updated_by = by
        self.save(update_fields=["status", "published_at", "updated_by", "updated_at"])

    @transaction.atomic
    def submit(self, intern, *, file=None, link="", comment="") -> AssignmentSubmission:
        if not self.is_open:
            raise ValidationError(_("This assignment is not open for submissions."))
        if not file and not link:
            raise ValidationError(_("Attach a file or give a link."))
        submission, _created = (
            AssignmentSubmission.objects.select_for_update().get_or_create(
                assignment=self,
                intern=intern,
                defaults={"created_by": intern},
            )
        )
        if submission.status in (
            SubmissionStatus.SUBMITTED,
            SubmissionStatus.VALIDATED,
        ):
            raise ValidationError(_("Your work is already handed in."))
        if file:
            submission.file = file
        elif link:
            submission.file = ""
        submission.link = link
        submission.comment = comment
        submission.status = SubmissionStatus.SUBMITTED
        submission.submitted_at = timezone.now()
        submission.reviewed_at = None
        submission.reviewed_by = None
        submission.review_comment = ""
        submission.sticker = None
        submission.updated_by = intern
        submission.save()
        return submission


class AssignmentSubmission(BaseModel):
    assignment = models.ForeignKey(
        Assignment,
        on_delete=models.PROTECT,
        related_name="submissions",
        verbose_name=_("assignment"),
    )
    intern = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assignment_submissions",
        verbose_name=_("intern"),
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_assignment_submissions",
        verbose_name=_("reviewed by"),
    )
    file = models.FileField(
        _("file"),
        upload_to=training_file_path,
        max_length=255,
        blank=True,
        default="",
        validators=[validate_upload],
    )
    link = models.URLField(_("link"), blank=True, default="")
    comment = models.TextField(_("comment"), blank=True, default="")
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.TO_DO,
    )
    submitted_at = models.DateTimeField(_("submitted at"), null=True, blank=True)
    reviewed_at = models.DateTimeField(_("reviewed at"), null=True, blank=True)
    review_comment = models.TextField(_("review comment"), blank=True, default="")
    sticker = models.CharField(
        _("sticker"),
        max_length=30,
        choices=FeedbackSticker.choices,
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "assignment_submissions"
        verbose_name = _("assignment submission")
        verbose_name_plural = _("assignment submissions")
        ordering = ["-submitted_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status=SubmissionStatus.TO_DO) | ~Q(file="") | ~Q(link=""),
                name="assignment_submissions_check_1",
            ),
            models.CheckConstraint(
                condition=~Q(
                    status__in=[SubmissionStatus.VALIDATED, SubmissionStatus.REJECTED],
                )
                | Q(reviewed_at__isnull=False),
                name="assignment_submissions_check_2",
            ),
            models.UniqueConstraint(
                fields=["assignment", "intern"],
                condition=NOT_DELETED,
                name="assignment_submissions_one_per_intern",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.intern} · {self.assignment}"

    def review(self, by, *, validated: bool, comment="", sticker=None) -> None:
        if self.status != SubmissionStatus.SUBMITTED:
            raise ValidationError(_("Only handed-in work can be reviewed."))
        if not validated and not comment:
            raise ValidationError(_("Explain what must be improved."))
        self.status = (
            SubmissionStatus.VALIDATED if validated else SubmissionStatus.REJECTED
        )
        self.reviewed_by = by
        self.reviewed_at = timezone.now()
        self.review_comment = comment
        self.sticker = sticker or None
        self.updated_by = by
        self.save()
