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
from .dashboards import build_dashboard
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
    return render(request, "dashboard/home.html", build_dashboard(request.user))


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
