"""Daily attendance of every user (FR-043, proposed addition)."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel
from utils.enum import AttendanceMethod
from utils.enum import AttendanceStatus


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
