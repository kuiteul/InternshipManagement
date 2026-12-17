from django.contrib import admin

from .models import Attachment
from .models import Message


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("author", "project", "task", "sent_at")
    search_fields = ("body",)


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ("file_name", "mime_type", "size_bytes", "uploaded_at")
