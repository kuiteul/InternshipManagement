from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel
from utils.enum import (
    DailyReportStatus,
    FeedbackSticker,
    SubmissionStatus,
)


class AssignmentSubmission(BaseModel):
    assignment = models.ForeignKey(
        "training.Assignment",
        on_delete=models.PROTECT,
        related_name="submissions",
        verbose_name=_("assignment"),
    )

    intern = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="assignment_submissions",
        verbose_name=_("intern"),
    )

    status = models.CharField(
        _("status"),
        max_length=20,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.TO_DO,
    )

    file = models.FileField(
        _("file"),
        upload_to="submissions/assignments/",
        blank=True,
        null=True,
    )

    link = models.URLField(
        _("link"),
        blank=True,
    )

    submitted_at = models.DateTimeField(
        _("submitted at"),
        null=True,
        blank=True,
    )

    validated_at = models.DateTimeField(
        _("validated at"),
        null=True,
        blank=True,
    )

    validated_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        related_name="validated_submissions",
        verbose_name=_("validated by"),
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = _("assignment submission")
        verbose_name_plural = _("assignment submissions")

        constraints = [
            models.UniqueConstraint(
                fields=["assignment", "intern"],
                name="unique_assignment_submission_per_intern",
            ),
        ]

    def __str__(self):
        return f"{self.intern} - {self.assignment}"
