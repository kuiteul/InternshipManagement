from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from internship_management.discussions.models import Attachment
from utils.enum import FeedbackKind
from utils.enum import RoleCode

from .forms import DailyReportForm
from .forms import FeedbackForm
from .models import DailyReport
from .models import default_recipient


def _get_report(request, report_id):
    report = get_object_or_404(
        DailyReport.objects.select_related("author", "recipient", "task", "project"),
        pk=report_id,
    )
    user = request.user
    if user.pk == report.author_id:
        return report
    if user.pk == report.recipient_id and not report.is_draft:
        return report
    if (
        user.is_superuser or user.role.code == RoleCode.COMPANY_MANAGER
    ) and not report.is_draft:
        return report
    raise PermissionDenied


@login_required
def report_list(request):
    user = request.user
    return render(
        request,
        "reports/report_list.html",
        {
            "sent": DailyReport.objects.filter(author=user).select_related(
                "recipient",
                "task",
                "project",
            )[:50],
            "received": DailyReport.objects.filter(recipient=user)
            .exclude(status="DRAFT")
            .select_related("author", "task", "project")[:50],
        },
    )


def _save_report(request, form, report=None):
    kind, subject = form.subject_object()
    report = form.save(commit=False)
    report.author = request.user
    report.task = subject if kind == "task" else None
    report.project = subject if kind == "project" else None
    recipient = default_recipient(
        request.user,
        task=report.task,
        project=report.project,
    )
    if recipient is None:
        form.add_error(
            "subject",
            _("No one can receive this report yet. Ask to join a department."),
        )
        return None
    report.recipient = recipient
    report.updated_by = request.user
    if not report.pk:
        report.created_by = request.user
    with transaction.atomic():
        report.save()
        upload = form.cleaned_data.get("attachment")
        if upload:
            try:
                Attachment.store(upload, request.user, daily_report=report)
            except ValidationError as error:
                transaction.set_rollback(True)
                form.add_error("attachment", error)
                return None
        if "submit" in request.POST:
            report.submit()
    return report


@login_required
def report_create(request):
    form = DailyReportForm(
        request.POST or None,
        request.FILES or None,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        report = _save_report(request, form)
        if report:
            messages.success(
                request,
                _("Report sent.") if not report.is_draft else _("Draft saved."),
            )
            return redirect(report)
    return render(request, "reports/report_form.html", {"form": form})


@login_required
def report_update(request, report_id):
    report = _get_report(request, report_id)
    if report.author_id != request.user.pk or not report.is_draft:
        raise PermissionDenied
    form = DailyReportForm(
        request.POST or None,
        request.FILES or None,
        instance=report,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        saved = _save_report(request, form, report)
        if saved:
            messages.success(
                request,
                _("Report sent.") if not saved.is_draft else _("Draft saved."),
            )
            return redirect(saved)
    return render(request, "reports/report_form.html", {"form": form, "report": report})


@login_required
def report_detail(request, report_id):
    report = _get_report(request, report_id)
    can_answer = not report.is_draft and request.user.pk in (
        report.recipient_id,
        report.author_id,
    )
    form = FeedbackForm(initial={"kind": FeedbackKind.COMMENT}) if can_answer else None
    if form is not None and request.user.pk == report.author_id:
        form.fields["kind"].choices = [
            (FeedbackKind.COMMENT, FeedbackKind.COMMENT.label),
        ]
    return render(
        request,
        "reports/report_detail.html",
        {
            "report": report,
            "feedbacks": report.feedbacks.select_related("author"),
            "form": form,
            "attachments": report.attachments.all(),
        },
    )


@require_POST
@login_required
def report_feedback(request, report_id):
    report = _get_report(request, report_id)
    form = FeedbackForm(request.POST)
    if form.is_valid():
        kind = form.cleaned_data["kind"]
        if request.user.pk == report.author_id:
            kind = FeedbackKind.COMMENT
        try:
            report.add_feedback(request.user, kind, form.cleaned_data["message"])
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            messages.success(request, _("Feedback sent."))
    return redirect(reverse("reports:detail", args=[report.pk]))
