from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from utils.enum import ProjectStatus

from .access import can_manage
from .access import can_view
from .access import creatable_departments
from .access import visible_projects
from .forms import ParticipantForm
from .forms import ProjectForm
from .forms import ProjectStatusForm
from .models import Participation
from .models import Project


def _get_project(request, project_id, *, manage=False):
    project = get_object_or_404(
        Project.objects.select_related("created_by", "coordinator"),
        pk=project_id,
    )
    allowed = (
        can_manage(request.user, project) if manage else can_view(request.user, project)
    )
    if not allowed:
        raise PermissionDenied
    return project


@login_required
def project_list(request):
    projects = visible_projects(request.user).select_related("coordinator")
    show_archived = request.GET.get("archived") == "1"
    if not show_archived:
        projects = projects.exclude(status=ProjectStatus.ARCHIVED)
    return render(
        request,
        "projects/project_list.html",
        {
            "projects": projects.prefetch_related("departments"),
            "show_archived": show_archived,
            "can_create": creatable_departments(request.user).exists(),
        },
    )


@login_required
def project_create(request):
    departments = creatable_departments(request.user)
    if not departments.exists():
        raise PermissionDenied
    form = ProjectForm(request.POST or None, departments=departments)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            project = form.save(commit=False)
            project.created_by = request.user
            project.updated_by = request.user
            project.save()
            form.save_m2m()
        messages.success(request, _("Project created."))
        return redirect(project)
    return render(
        request,
        "components/form_page.html",
        {
            "form": form,
            "page_title": _("New project"),
            "page_kicker": _("Projects"),
            "back_url": reverse("projects:list"),
        },
    )


@login_required
def project_detail(request, project_id):
    project = _get_project(request, project_id)
    manage = can_manage(request.user, project)
    context = {
        "project": project,
        "can_manage": manage,
        "participations": project.current_participations(),
        "project_tasks": project.tasks.filter(parent__isnull=True).select_related(
            "project"
        ),
        "participant_form": ParticipantForm(project=project) if manage else None,
        "status_form": ProjectStatusForm(initial={"status": project.status})
        if manage
        else None,
    }
    return render(request, "projects/project_detail.html", context)


@login_required
def project_update(request, project_id):
    project = _get_project(request, project_id, manage=True)
    departments = creatable_departments(request.user) | project.departments.all()
    form = ProjectForm(
        request.POST or None, instance=project, departments=departments.distinct()
    )
    if request.method == "POST" and form.is_valid():
        project = form.save(commit=False)
        project.updated_by = request.user
        project.save()
        form.save_m2m()
        messages.success(request, _("Project updated."))
        return redirect(project)
    return render(
        request,
        "components/form_page.html",
        {
            "form": form,
            "page_title": _("Edit project"),
            "page_kicker": project.title,
            "back_url": project.get_absolute_url(),
        },
    )


@require_POST
@login_required
def project_set_status(request, project_id):
    project = _get_project(request, project_id, manage=True)
    form = ProjectStatusForm(request.POST)
    if form.is_valid():
        project.set_status(form.cleaned_data["status"], by=request.user)
        messages.success(request, _("Project status updated."))
    return redirect(project)


@require_POST
@login_required
def participant_add(request, project_id):
    project = _get_project(request, project_id, manage=True)
    form = ParticipantForm(request.POST, project=project)
    if form.is_valid():
        Participation.objects.create(
            project=project,
            user=form.cleaned_data["user"],
            project_role=form.cleaned_data["project_role"],
            created_by=request.user,
            updated_by=request.user,
        )
        messages.success(request, _("Participant added."))
    else:
        messages.error(request, _("Choose a person who is not already in the project."))
    return redirect(project)


@require_POST
@login_required
def participant_remove(request, project_id, participation_id):
    project = _get_project(request, project_id, manage=True)
    participation = get_object_or_404(
        Participation,
        pk=participation_id,
        project=project,
        left_on__isnull=True,
    )
    participation.leave(by=request.user)
    messages.success(request, _("Participant removed. Their history is kept."))
    return redirect(project)
