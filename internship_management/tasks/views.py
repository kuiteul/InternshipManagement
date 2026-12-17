from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from internship_management.organization.models import Department
from internship_management.projects.models import Project
from internship_management.users.models import User
from utils.enum import RoleCode

from . import access
from .forms import AssignForm
from .forms import CommentForm
from .forms import DeadlineForm
from .forms import ProgressForm
from .forms import ProposalDecisionForm
from .forms import ProposalForm
from .forms import ReasonForm
from .forms import ReopenDecisionForm
from .forms import ReviewForm
from .forms import SubmitForm
from .forms import TaskForm
from .models import Task


def _get_task(request, task_id):
    task = get_object_or_404(
        Task.objects.select_related(
            "project", "department", "parent", "validator", "created_by"
        ),
        pk=task_id,
    )
    if not access.can_view(request.user, task):
        raise PermissionDenied
    return task


def _validators(user):
    return User.objects.filter(is_active=True).exclude(
        role__code=RoleCode.INTERN
    ) | User.objects.filter(
        pk=user.pk,
    )


@login_required
def task_list(request):
    user = request.user
    tasks = access.visible_tasks(user)
    return render(
        request,
        "tasks/task_list.html",
        {
            "assigned": Task.objects.assigned_to(user)
            .open()
            .select_related("project", "department"),
            "to_validate": Task.objects.filter(validator=user)
            .open()
            .select_related(
                "project",
                "department",
            ),
            "overdue": tasks.overdue(),
            "departments": [
                d
                for d in Department.objects.filter(is_active=True)
                if access.can_create_in_department(user, d)
            ],
        },
    )


@login_required
def task_create(request):
    user = request.user
    project = department = parent = None
    if request.GET.get("parent"):
        parent = get_object_or_404(Task, pk=request.GET["parent"])
        if not access.can_create_subtask(user, parent):
            raise PermissionDenied
        project, department = parent.project, parent.department
    elif request.GET.get("project"):
        project = get_object_or_404(Project, pk=request.GET["project"])
        if not access.can_create_in_project(user, project):
            raise PermissionDenied
    elif request.GET.get("department"):
        department = get_object_or_404(Department, pk=request.GET["department"])
        if not access.can_create_in_department(user, department):
            raise PermissionDenied
    else:
        raise PermissionDenied
    form = TaskForm(
        request.POST or None,
        assignees=access.assignable_users(project=project, department=department),
        validators=_validators(user),
        initial={"validator": user.pk, "weight": 1},
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            task = form.save(commit=False)
            task.project, task.department, task.parent = project, department, parent
            task.created_by = user
            task.updated_by = user
            task.save()
            task.log(user, "CREATED", task.title)
            if form.cleaned_data.get("assignee"):
                task.assign(form.cleaned_data["assignee"], by=user)
        messages.success(request, _("Task created."))
        return redirect(task)
    scope = parent or project or department
    return render(
        request,
        "components/form_page.html",
        {
            "form": form,
            "page_title": _("New subtask") if parent else _("New task"),
            "page_kicker": str(scope),
            "back_url": scope.get_absolute_url()
            if hasattr(scope, "get_absolute_url")
            else "",
        },
    )


@login_required
def task_detail(request, task_id):
    task = _get_task(request, task_id)
    user = request.user
    manage = access.can_manage(user, task)
    is_assignee = task.assignee == user
    is_validator = user.pk == task.validator_id or user.is_superuser
    assignees = access.assignable_users(
        project=task.project, department=task.department
    )
    context = {
        "task": task,
        "can_manage": manage and task.is_open,
        "is_assignee": is_assignee,
        "is_validator": is_validator,
        "can_add_subtask": access.can_create_subtask(user, task),
        "can_decide_reopen": access.can_decide_reopen(user, task),
        "pending_submission": task.pending_submission(),
        "pending_proposal": task.pending_proposal(),
        "pending_reopen": task.pending_reopen(),
        "subtasks": task.subtasks.select_related("validator"),
        "events": task.events.select_related("actor"),
        "proposals": task.deadline_proposals.select_related(
            "proposed_by", "decided_by"
        ),
        "submissions": task.submissions.select_related("submitted_by", "reviewed_by").prefetch_related(
            "attachments",
        ),
        "assignments": task.assignments.select_related("assignee", "assigned_by"),
        "forms": {
            "assign": AssignForm(assignees=assignees),
            "proposal": ProposalForm(),
            "proposal_decision": ProposalDecisionForm(),
            "deadline": DeadlineForm(),
            "progress": ProgressForm(initial={"percent": task.progress_percent}),
            "submit": SubmitForm(),
            "review": ReviewForm(),
            "reopen": ReasonForm(),
            "reopen_decision": ReopenDecisionForm(),
            "cancel": ReasonForm(),
        },
    }
    return render(request, "tasks/task_detail.html", context)


@require_POST
@login_required
def task_action(request, task_id, action):  # noqa: C901, PLR0912
    task = _get_task(request, task_id)
    user = request.user
    post = request.POST
    try:
        if action == "assign":
            if not access.can_manage(user, task):
                raise PermissionDenied
            form = AssignForm(
                post,
                assignees=access.assignable_users(
                    project=task.project, department=task.department
                ),
            )
            _require_valid(form)
            task.assign(form.cleaned_data["assignee"], by=user)
        elif action == "propose":
            form = ProposalForm(post)
            _require_valid(form)
            task.propose_deadline(
                user,
                deadline=form.cleaned_data["deadline"],
                hours=form.cleaned_data["hours"],
                justification=form.cleaned_data["justification"],
            )
        elif action == "decide-proposal":
            if not access.can_manage(user, task):
                raise PermissionDenied
            proposal = task.pending_proposal()
            form = ProposalDecisionForm(post)
            _require_valid(form)
            if proposal is None:
                raise ValidationError(_("No proposal is waiting."))
            task.decide_proposal(
                proposal,
                user,
                form.cleaned_data["decision"],
                deadline=form.cleaned_data["deadline"],
                comment=form.cleaned_data["comment"],
            )
        elif action == "deadline":
            if not access.can_manage(user, task):
                raise PermissionDenied
            form = DeadlineForm(post)
            _require_valid(form)
            task.change_deadline(
                user, form.cleaned_data["deadline"], form.cleaned_data["comment"]
            )
        elif action == "progress":
            form = ProgressForm(post)
            _require_valid(form)
            task.update_progress(user, form.cleaned_data["percent"])
        elif action == "submit":
            form = SubmitForm(post, request.FILES)
            _require_valid(form)
            with transaction.atomic():
                submission = task.submit(user, form.cleaned_data["text"])
                if form.cleaned_data.get("attachment"):
                    from internship_management.discussions.models import Attachment  # noqa: PLC0415

                    Attachment.store(form.cleaned_data["attachment"], user, task_submission=submission)
        elif action == "review":
            form = ReviewForm(post)
            _require_valid(form)
            submission = task.pending_submission()
            if submission is None:
                raise ValidationError(_("No submission is waiting."))
            task.review(
                submission,
                user,
                validate=form.cleaned_data["decision"] == "validate",
                reason=form.cleaned_data["reason"],
            )
        elif action == "reopen":
            form = ReasonForm(post)
            _require_valid(form)
            task.request_reopen(user, form.cleaned_data["text"])
        elif action == "decide-reopen":
            if not access.can_decide_reopen(user, task):
                raise PermissionDenied
            form = ReopenDecisionForm(post)
            _require_valid(form)
            pending = task.pending_reopen()
            if pending is None:
                raise ValidationError(_("No request is waiting."))
            task.decide_reopen(
                pending,
                user,
                approve=form.cleaned_data["decision"] == "approve",
                comment=form.cleaned_data["comment"],
            )
        elif action == "cancel":
            if not access.can_manage(user, task):
                raise PermissionDenied
            form = ReasonForm(post)
            _require_valid(form)
            task.cancel(user, form.cleaned_data["text"])
        else:
            raise PermissionDenied
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(request, _("Task updated."))
    return redirect(task)


def _require_valid(form):
    if not form.is_valid():
        errors = [str(e) for errs in form.errors.values() for e in errs]
        raise ValidationError(errors or _("Check the form."))
