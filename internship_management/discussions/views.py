from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import FileResponse
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from internship_management.projects.models import Project
from internship_management.tasks.models import Task

from .access import can_download
from .access import can_use_space
from .access import mentionable_users
from .forms import MessageForm
from .models import Attachment
from .models import Message


@require_POST
@login_required
def post_message(request, kind, space_id):
    model = {"project": Project, "task": Task}.get(kind)
    if model is None:
        raise Http404
    space = get_object_or_404(model, pk=space_id)
    if not can_use_space(request.user, space):
        raise PermissionDenied
    form = MessageForm(
        request.POST,
        request.FILES,
        mentionable=mentionable_users(space),
    )
    if form.is_valid():
        try:
            with transaction.atomic():
                message = Message.objects.create(
                    author=request.user,
                    body=form.cleaned_data["body"],
                    created_by=request.user,
                    updated_by=request.user,
                    **{kind: space},
                )
                message.mentions.set(form.cleaned_data["mentions"])
                upload = form.cleaned_data.get("attachment")
                if upload:
                    Attachment.store(upload, request.user, message=message)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
    else:
        messages.error(request, _("The message could not be sent. Check the fields."))
    return redirect(f"{space.get_absolute_url()}#discussion")


@login_required
def download_attachment(request, attachment_id):
    attachment = get_object_or_404(
        Attachment.objects.select_related(
            "message",
            "daily_report",
            "task_submission__task",
        ),
        pk=attachment_id,
    )
    if not can_download(request.user, attachment):
        raise PermissionDenied
    return FileResponse(
        attachment.file.open("rb"),
        as_attachment=True,
        filename=attachment.file_name,
        content_type=attachment.mime_type,
    )
