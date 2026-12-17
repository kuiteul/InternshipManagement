from __future__ import annotations

from typing import TYPE_CHECKING

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import DetailView
from django.views.generic import RedirectView
from django.views.generic import UpdateView
from django.contrib.auth import authenticate
from django.contrib.auth import login, logout
from django.db.models import Q

from .forms import LoginForm
from .forms import SignupForm

from internship_management.users.models import User
from django.shortcuts import render, redirect

from django.core.mail import send_mail
from django.contrib import messages
from .forms import OTPForm
from .models import OTP, User
from internship_management.attendance.models import Attendance
from internship_management.notifications.models import Notification
from internship_management.organization.models import Group
from internship_management.organization.models import InternEnrollment
from internship_management.organization.models import Invitation
from internship_management.organization.models import Speciality
from internship_management.organization.models import Supervision
from internship_management.submission.models import AssignmentSubmission
from internship_management.reports.models import DailyReport
from internship_management.tasks.models import Task
from internship_management.training.models import Assignment
from utils.enum import RoleCode


if TYPE_CHECKING:
    from django.db.models import QuerySet


class UserDetailView(LoginRequiredMixin, DetailView):
    model = User
    slug_field = "id"
    slug_url_kwarg = "id"


user_detail_view = UserDetailView.as_view()


class UserUpdateView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = User
    fields = ["first_name", "last_name", "phone_number", "job_title"]
    success_message = _("Information successfully updated")

    def get_success_url(self) -> str:
        assert self.request.user.is_authenticated  # type guard
        return self.request.user.get_absolute_url()

    def get_object(self, queryset: QuerySet | None = None) -> User:
        assert self.request.user.is_authenticated  # type guard
        return self.request.user


user_update_view = UserUpdateView.as_view()


class UserRedirectView(LoginRequiredMixin, RedirectView):
    permanent = False

    def get_redirect_url(self) -> str:
        return reverse("users:detail", kwargs={"pk": self.request.user.pk})


user_redirect_view = UserRedirectView.as_view()


def notifications_view(request):
    if not request.user.is_authenticated:
        return redirect("users:login")

    space = dashboard_space(request.user)
    notifications = Notification.objects.filter(
        Q(intern=request.user) | Q(supervisor=request.user),
    )
    return render(
        request,
        "dashboard/notifications.html",
        {
            "notifications": notifications,
            "unread_notifications": notifications.filter(is_read=False).count(),
            "role": space,
            "role_label": request.user.role.name,
        },
    )


# Which dashboard each standard role sees. Department managers and employees
# share the supervision space until their own OWMP dashboards are built.
DASHBOARD_SPACES = {
    RoleCode.COMPANY_MANAGER: "ADMIN",
    RoleCode.DEPARTMENT_MANAGER: "SUPERVISOR",
    RoleCode.EMPLOYEE: "SUPERVISOR",
    RoleCode.INTERN: "INTERN",
}


def dashboard_space(user) -> str:
    if user.is_superuser:
        return "ADMIN"
    return DASHBOARD_SPACES[user.role.code]


def dashboard(request):
    if not request.user.is_authenticated:
        return redirect("users:login")

    role = dashboard_space(request.user)

    context = {
        "user": request.user,
        "role": role,
        "role_label": request.user.role.name,
        "notifications": [],
    }

    dashboard_template = {
        "ADMIN": "dashboard/admin/page/index.html",
        "SUPERVISOR": "dashboard/supervisor/page/index.html",
        "INTERN": "dashboard/intern/page/index.html",
    }[role]

    if role == "ADMIN":
        total_attendance = Attendance.objects.count()
        present_attendance = Attendance.objects.filter(status="PRESENT").count()
        live_tasks = Task.objects.exclude(status="CANCELLED")
        validated_tasks = live_tasks.filter(status="VALIDATED").count()
        context.update(
            {
                "stats": [
                    {"label": "Total interns", "value": User.objects.filter(role__code=RoleCode.INTERN).count(), "tone": "blue"},
                    {"label": "Employees", "value": User.objects.filter(role__code=RoleCode.EMPLOYEE).count(), "tone": "green"},
                    {"label": "Active groups", "value": Group.objects.filter(enrollments__is_active=True).distinct().count(), "tone": "navy"},
                    {"label": "Departments", "value": Speciality.objects.count(), "tone": "bright"},
                ],
                "attendance_rate": round((present_attendance / total_attendance) * 100) if total_attendance else 0,
                "progress_rate": round(validated_tasks * 100 / live_tasks.count()) if live_tasks.count() else 0,
                "pending_invitations": Invitation.objects.filter(status="PENDING").count(),
                "pending_reviews": AssignmentSubmission.objects.filter(status="SUBMITTED").count(),
                "recent_users": User.objects.order_by("-date_joined")[:5],
                "unread_notifications": 0,
            },
        )
    elif role == "SUPERVISOR":
        supervisor = request.user
        supervisions = Supervision.objects.filter(supervisor=supervisor, is_active=True)
        enrollments = InternEnrollment.objects.filter(group__supervisions__in=supervisions, is_active=True).select_related("intern", "group")
        intern_ids = enrollments.values_list("intern_id", flat=True)
        total_attendance = Attendance.objects.filter(enrollment__in=enrollments).count()
        present_attendance = Attendance.objects.filter(enrollment__in=enrollments, status="PRESENT").count()
        context.update(
            {
                "stats": [
                    {"label": "Assigned interns", "value": enrollments.values("intern_id").distinct().count(), "tone": "blue"},
                    {"label": "Attendance rate", "value": f"{round((present_attendance / total_attendance) * 100) if total_attendance else 0}%", "tone": "green"},
                    {"label": "Pending submissions", "value": AssignmentSubmission.objects.filter(intern_id__in=intern_ids, status="SUBMITTED").count(), "tone": "bright"},
                    {"label": "Reports to review", "value": DailyReport.objects.filter(recipient=supervisor, status="SUBMITTED").count(), "tone": "navy"},
                ],
                "assigned_interns": enrollments[:8],
                "active_groups": supervisions.select_related("group__speciality"),
                "pending_reviews": AssignmentSubmission.objects.filter(intern_id__in=intern_ids, status="SUBMITTED").select_related("intern", "assignment").order_by("-submitted_at")[:5],
                "unread_notifications": Notification.objects.filter(supervisor=supervisor, is_read=False).count(),
            },
        )
    else:
        intern = request.user
        enrollments = InternEnrollment.objects.filter(intern=intern, is_active=True).select_related("group__speciality")
        assignments = Assignment.objects.filter(module__training_program__group__enrollments__in=enrollments, status="PUBLISHED").distinct()
        submissions = AssignmentSubmission.objects.filter(intern=intern)
        total_assignments = assignments.count()
        validated_assignments = submissions.filter(status="VALIDATED").count()
        attendance = Attendance.objects.filter(enrollment__in=enrollments)
        present = attendance.filter(status="PRESENT").count()
        context.update(
            {
                "stats": [
                    {"label": _("Overall progress"), "value": f"{round((validated_assignments / total_assignments) * 100) if total_assignments else 0}%", "tone": "blue", "icon": "progress"},
                    {"label": _("Attendance"), "value": f"{round((present / attendance.count()) * 100) if attendance.count() else 0}%", "tone": "green", "icon": "attendance"},
                    {"label": _("Pending assignments"), "value": submissions.exclude(status="VALIDATED").count(), "tone": "bright", "icon": "assignments"},
                    {"label": _("Submitted"), "value": submissions.filter(status__in=["SUBMITTED", "VALIDATED"]).count(), "tone": "navy", "icon": "report"},
                ],
                "enrollments": enrollments,
                "recent_reports": DailyReport.objects.filter(author=intern).order_by("-report_date")[:5],
                "recent_submissions": submissions.select_related("assignment").order_by("-updated_at")[:5],
                "unread_notifications": Notification.objects.filter(intern=intern, is_read=False).count(),
            },
        )
    return render(
        request,
        dashboard_template,
        context,
    )

def signup(request):
    if request.method == "POST":
        form = SignupForm(request.POST)

        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False
            user.save()

            code = OTP.generate_code()

            OTP.objects.create(
                user=user,
                code=code,
            )

            email_sent = send_mail(
                subject="Your Internship Management OTP",
                message=f"Your OTP code is: {code}\n\nThis code is valid for 5 minutes.",
                from_email=None,
                recipient_list=[user.email],
                fail_silently=True,
            )

            if email_sent:
                messages.info(request, "A verification code was sent to your email address.")
            else:
                messages.warning(
                    request,
                    "Your account was created, but the verification email could not be sent. "
                    "Please contact an administrator or retry after email is configured.",
                )

            request.session["otp_user_id"] = str(user.id)

            return redirect("users:otp")

    else:
        form = SignupForm()

    return render(
        request,
        "users/signup.html",
        {"form": form},
    )

def otp(request):
    user_id = request.session.get("otp_user_id")

    if not user_id:
        return redirect("users:signup")

    user = User.objects.get(id=user_id)

    if request.method == "POST":
        form = OTPForm(request.POST)

        if form.is_valid():
            code = form.cleaned_data["code"]

            otp_code = OTP.objects.filter(
                user=user,
                code=code,
                is_used=False,
            ).order_by("-created_at").first()

            if otp_code and otp_code.is_valid():
                otp_code.is_used = True
                otp_code.save()

                user.is_active = True
                user.save()

                del request.session["otp_user_id"]

                login(request, user)
                messages.success(request, "Your email has been verified. Welcome to InPACE!")
                return redirect(settings.LOGIN_REDIRECT_URL)

            form.add_error(
                "code",
                "Invalid or expired OTP code.",
            )

    else:
        form = OTPForm()

    return render(
        request,
        "users/otp.html",
        {"form": form},
    )

def login_view(request):
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data["email"].strip()
            password = form.cleaned_data["password"]
            account = User.objects.filter(email__iexact=email).first()

            # Give users a useful explanation when signup created the account
            # but email/OTP verification has not been completed yet.
            if account and not account.is_active and account.check_password(password):
                form.add_error(
                    None,
                    "Your account is not active yet. Please complete email verification before signing in.",
                )
                return render(request, "users/login.html", {"form": form})

            user = authenticate(
                request,
                email=account.email if account else email,
                password=password,
            )
            if user is not None:
                login(request, user)
                return redirect(settings.LOGIN_REDIRECT_URL)

            form.add_error(None, "Invalid email or password.")
    else:
        form = LoginForm()

    return render(
        request,
        "users/login.html",
        {"form": form},
    )
def logout_view(request):
    logout(request)
    return redirect("users:login")
