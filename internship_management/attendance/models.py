"""Daily attendance of every user (FR-043, proposed addition)."""

from datetime import datetime
from datetime import time
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel
from utils.enum import AttendanceMethod
from utils.enum import AttendanceStatus


def workday_start() -> time:
    """Company working hours are a setting (OWMP design decision)."""
    value = getattr(settings, "OWMP_WORKDAY_START", "08:00")
    return datetime.strptime(value, "%H:%M").time()  # noqa: DTZ007


def late_after() -> time:
    grace = getattr(settings, "OWMP_LATE_AFTER_MINUTES", 15)
    start = datetime.combine(datetime(2000, 1, 1).date(), workday_start())  # noqa: DTZ001
    return (start + timedelta(minutes=grace)).time()


class Attendance(BaseModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="attendances",
        verbose_name=_("person"),
    )
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attendances_recorded",
        verbose_name=_("recorded by"),
    )
    work_date = models.DateField(_("date"))
    check_in = models.TimeField(_("check in"), null=True, blank=True)
    check_out = models.TimeField(_("check out"), null=True, blank=True)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=AttendanceStatus.choices,
    )
    method = models.CharField(
        _("method"),
        max_length=20,
        choices=AttendanceMethod.choices,
        default=AttendanceMethod.MANUAL,
    )

    class Meta:
        db_table = "attendances"
        verbose_name = _("attendance")
        verbose_name_plural = _("attendance records")
        ordering = ["-work_date", "user__first_name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(check_out__isnull=True)
                | Q(check_in__isnull=True)
                | Q(check_out__gt=models.F("check_in")),
                name="attendances_check_1",
            ),
            models.UniqueConstraint(
                fields=["user", "work_date"],
                condition=Q(is_deleted=False),
                name="attendances_one_per_day",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.work_date}"

    @classmethod
    def check_in_now(cls, user, at=None) -> Attendance:
        at = timezone.localtime(at)
        now = at.time().replace(microsecond=0)
        today = at.date()
        if cls.objects.filter(user=user, work_date=today).exists():
            raise ValidationError(_("Your attendance for today is already recorded."))
        return cls.objects.create(
            user=user,
            recorded_by=user,
            work_date=today,
            check_in=now,
            status=AttendanceStatus.LATE
            if now > late_after()
            else AttendanceStatus.PRESENT,
            method=AttendanceMethod.SELF_CHECK_IN,
            created_by=user,
            updated_by=user,
        )

    def check_out_now(self, user, at=None) -> None:
        now = timezone.localtime(at).time().replace(microsecond=0)
        if self.check_in is None or self.check_out is not None:
            raise ValidationError(_("Check in first; you can check out once."))
        if now <= self.check_in:
            raise ValidationError(_("Check-out must come after check-in."))
        self.check_out = now
        self.updated_by = user
        self.save(update_fields=["check_out", "updated_by", "updated_at"])

    @classmethod
    def record(
        cls, person, by, work_date, status, check_in=None, check_out=None
    ) -> Attendance:
        record, _created = cls.objects.update_or_create(
            user=person,
            work_date=work_date,
            defaults={
                "status": status,
                "check_in": check_in,
                "check_out": check_out,
                "recorded_by": by,
                "method": AttendanceMethod.MANUAL,
                "updated_by": by,
            },
            create_defaults={
                "status": status,
                "check_in": check_in,
                "check_out": check_out,
                "recorded_by": by,
                "method": AttendanceMethod.MANUAL,
                "created_by": by,
                "updated_by": by,
            },
        )
        return record


def attendance_rate(records) -> int:
    """Share of recorded days on which the person came (present or late)."""
    total = records.count()
    if not total:
        return 0
    came = records.exclude(status=AttendanceStatus.ABSENT).count()
    return round(came * 100 / total)
