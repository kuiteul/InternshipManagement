"""Departments and memberships (FR-008 to FR-012).

Every action is checked on the server with `User.has_access`, scoped to the
department it targets (FR-006). Hiding a button is never the only guard.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from utils.enum import MembershipStatus

from .forms import AppointManagerForm
from .forms import DepartmentForm
from .models import Department
from .models import Membership


def _require(user, code, department=None):
    if not user.has_access(code, department=department):
        raise PermissionDenied


def _error_text(error: ValidationError) -> str:
    return " ".join(error.messages)


@login_required
def department_list(request):
    departments = Department.objects.select_related("manager").annotate(
        member_count=Count(
            "memberships",
            filter=Q(
                memberships__status=MembershipStatus.APPROVED,
                memberships__is_deleted=False,
            ),
        ),
    )
    if not request.user.has_access("department.update"):
        departments = departments.filter(is_active=True)
    return render(
        request,
        "departments/department_list.html",
        {
            "departments": departments,
            "can_create": request.user.has_access("department.create"),
            "my_memberships": Membership.objects.filter(user=request.user)
            .exclude(status=MembershipStatus.REJECTED)
            .select_related("department"),
        },
    )


@login_required
def department_create(request):
    _require(request.user, "department.create")
    form = DepartmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        department = form.save(commit=False)
        department.created_by = request.user
        department.updated_by = request.user
        department.save()
        messages.success(request, _("Department created."))
        return redirect("departments:detail", department_id=department.pk)
    return render(request, "departments/department_form.html", {"form": form})


@login_required
def department_detail(request, department_id):
    department = get_object_or_404(
        Department.objects.select_related("manager"), pk=department_id
    )
    user = request.user
    if not department.is_active and not user.has_access("department.update"):
        raise PermissionDenied
    can_approve = user.has_access("membership.approve", department=department)
    members = department.memberships.filter(
        status=MembershipStatus.APPROVED
    ).select_related(
        "user__role",
    )
    own = department.memberships.filter(
        user=user,
        status__in=[MembershipStatus.PENDING, MembershipStatus.APPROVED],
    ).first()
    return render(
        request,
        "departments/department_detail.html",
        {
            "department": department,
            "members": members,
            "pending": (
                department.memberships.filter(
                    status=MembershipStatus.PENDING
                ).select_related(
                    "user__role",
                )
                if can_approve
                else []
            ),
            "own_membership": own,
            "can_update": user.has_access("department.update", department=department),
            "can_deactivate": user.has_access(
                "department.deactivate", department=department
            ),
            "can_appoint": user.has_access(
                "department.appoint_manager", department=department
            ),
            "can_approve": can_approve,
            "appoint_form": AppointManagerForm(
                initial={"manager": department.manager_id}
            ),
        },
    )


@login_required
def department_update(request, department_id):
    department = get_object_or_404(Department, pk=department_id)
    _require(request.user, "department.update", department)
    form = DepartmentForm(request.POST or None, instance=department)
    if request.method == "POST" and form.is_valid():
        department = form.save(commit=False)
        department.updated_by = request.user
        department.save()
        messages.success(request, _("Department updated."))
        return redirect("departments:detail", department_id=department.pk)
    return render(
        request,
        "departments/department_form.html",
        {"form": form, "department": department},
    )


@require_POST
@login_required
def department_toggle_active(request, department_id):
    department = get_object_or_404(Department, pk=department_id)
    _require(request.user, "department.deactivate", department)
    if department.is_active:
        department.deactivate(by=request.user)
        messages.success(request, _("Department deactivated."))
    else:
        department.reactivate(by=request.user)
        messages.success(request, _("Department reactivated."))
    return redirect("departments:detail", department_id=department.pk)


@require_POST
@login_required
def department_appoint_manager(request, department_id):
    department = get_object_or_404(Department, pk=department_id)
    _require(request.user, "department.appoint_manager", department)
    form = AppointManagerForm(request.POST)
    if form.is_valid():
        try:
            department.appoint_manager(form.cleaned_data["manager"], by=request.user)
        except ValidationError as error:
            messages.error(request, _error_text(error))
        else:
            messages.success(request, _("Department manager updated."))
    else:
        messages.error(request, _("Choose a valid manager."))
    return redirect("departments:detail", department_id=department.pk)


@require_POST
@login_required
def membership_request(request, department_id):
    department = get_object_or_404(Department, pk=department_id, is_active=True)
    exists = department.memberships.filter(
        user=request.user,
        status__in=[MembershipStatus.PENDING, MembershipStatus.APPROVED],
    ).exists()
    if exists:
        messages.info(
            request, _("You already belong to or asked to join this department.")
        )
    else:
        Membership.objects.create(
            user=request.user,
            department=department,
            created_by=request.user,
            updated_by=request.user,
        )
        messages.success(request, _("Your request was sent to the department manager."))
    return redirect("departments:detail", department_id=department.pk)


def _membership_action(request, membership_id, action):
    membership = get_object_or_404(
        Membership.objects.select_related("department", "user"),
        pk=membership_id,
    )
    department = membership.department
    user = request.user
    is_self = membership.user_id == user.pk
    try:
        if action in ("approve", "reject"):
            _require(user, "membership.approve", department)
            getattr(membership, action)(by=user)
        elif action == "primary":
            if not is_self:
                raise PermissionDenied
            membership.make_primary(by=user)
        elif action == "end":
            if not is_self:
                _require(user, "membership.approve", department)
            membership.end(by=user)
    except ValidationError as error:
        messages.error(request, _error_text(error))
    else:
        messages.success(request, _("Membership updated."))
    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect("departments:list")


@require_POST
@login_required
def membership_approve(request, membership_id):
    return _membership_action(request, membership_id, "approve")


@require_POST
@login_required
def membership_reject(request, membership_id):
    return _membership_action(request, membership_id, "reject")


@require_POST
@login_required
def membership_make_primary(request, membership_id):
    return _membership_action(request, membership_id, "primary")


@require_POST
@login_required
def membership_end(request, membership_id):
    return _membership_action(request, membership_id, "end")
