"""Project and task discussions, mentions and attachments (FR-035 to FR-037)."""

from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel

# NFR security: uploads are limited by type and size and served through a view
# that checks access, never from a public URL.
ALLOWED_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".txt",
    ".csv",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".zip",
}
MAX_UPLOAD_BYTES = getattr(settings, "OWMP_MAX_UPLOAD_BYTES", 10 * 1024 * 1024)


def validate_upload(file) -> None:
    extension = Path(file.name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValidationError(_("This file type is not allowed."))
    if file.size > MAX_UPLOAD_BYTES:
        raise ValidationError(
            _("The file is larger than %(mb)s MB."),
            params={"mb": MAX_UPLOAD_BYTES // (1024 * 1024)},
        )


def attachment_path(instance, filename) -> str:
    return f"attachments/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Message(BaseModel):
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="messages",
        verbose_name=_("author"),
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="messages",
    )
    task = models.ForeignKey(
        "tasks.Task",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="messages",
    )
    reply_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replies",
    )
    body = models.TextField(_("message"))
    sent_at = models.DateTimeField(_("sent at"), default=timezone.now)
    edited_at = models.DateTimeField(_("edited at"), null=True, blank=True)
    mentions = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="MessageMention",
        related_name="mentioned_in",
        blank=True,
    )

    class Meta(BaseModel.Meta):
        db_table = "messages"
        ordering = ["sent_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(project__isnull=False, task__isnull=True)
                | Q(project__isnull=True, task__isnull=False),
                name="messages_project_xor_task",
            ),
            models.CheckConstraint(
                condition=~Q(body=""),
                name="messages_body_not_empty",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.author}: {self.body[:40]}"

    @property
    def space(self):
        return self.project or self.task


class MessageMention(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(Message, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    class Meta:
        db_table = "message_mentions"
        constraints = [
            models.UniqueConstraint(
                fields=["message", "user"],
                name="message_mentions_pair",
            ),
        ]

    def __str__(self) -> str:
        return f"@{self.user}"


class Attachment(BaseModel):
    """A file joined to exactly one message, daily report or task submission."""

    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="attachments",
    )
    daily_report = models.ForeignKey(
        "reports.DailyReport",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="attachments",
    )
    task_submission = models.ForeignKey(
        "tasks.TaskSubmission",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="attachments",
    )
    file = models.FileField(_("file"), upload_to=attachment_path, max_length=255)
    file_name = models.CharField(_("file name"), max_length=255)
    mime_type = models.CharField(_("type"), max_length=100)
    size_bytes = models.BigIntegerField(_("size (bytes)"))
    uploaded_at = models.DateTimeField(_("uploaded at"), default=timezone.now)

    class Meta(BaseModel.Meta):
        db_table = "attachments"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        message__isnull=False,
                        daily_report__isnull=True,
                        task_submission__isnull=True,
                    )
                    | Q(
                        message__isnull=True,
                        daily_report__isnull=False,
                        task_submission__isnull=True,
                    )
                    | Q(
                        message__isnull=True,
                        daily_report__isnull=True,
                        task_submission__isnull=False,
                    )
                ),
                name="attachments_one_owner",
            ),
            models.CheckConstraint(
                condition=Q(size_bytes__gt=0),
                name="attachments_size_positive",
            ),
        ]

    def __str__(self) -> str:
        return self.file_name

    @classmethod
    def store(cls, upload, by, **owner) -> Attachment:
        validate_upload(upload)
        return cls.objects.create(
            file=upload,
            file_name=Path(upload.name).name[:255],
            mime_type=(
                getattr(upload, "content_type", "") or "application/octet-stream"
            )[:100],
            size_bytes=upload.size,
            created_by=by,
            updated_by=by,
            **owner,
        )
