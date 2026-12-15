from django.conf import settings
from django.contrib import admin
from django.contrib.auth import admin as auth_admin
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .forms import UserAdminChangeForm
from .forms import UserAdminCreationForm
from .models import OTP
from .models import Delegation
from .models import DelegationPermission
from .models import Permission
from .models import Role
from .models import RolePermission
from .models import User

if settings.DJANGO_ADMIN_FORCE_ALLAUTH:
    if "allauth.account" in settings.INSTALLED_APPS:
        from allauth.account.decorators import secure_admin_login

        # Force the `admin` sign in process to go through the `django-allauth` workflow:
        # https://docs.allauth.org/en/latest/common/admin.html#admin
        admin.autodiscover()
        admin.site.login = secure_admin_login(admin.site.login)  # type: ignore[method-assign]
    else:
        # Keep the optional setting safe when allauth is intentionally disabled.
        def admin_login_fallback(request):
            return redirect(f"{reverse(settings.LOGIN_URL)}?next={request.path}")

        admin.site.login = admin_login_fallback  # type: ignore[method-assign]


@admin.register(User)
class UserAdmin(auth_admin.UserAdmin):
    form = UserAdminChangeForm
    add_form = UserAdminCreationForm
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            _("Personal info"),
            {"fields": ("first_name", "last_name", "phone_number", "job_title")},
        ),
        (_("Account role"), {"fields": ("role",)}),
        (
            _("Platform access"),
            {"fields": ("is_active", "deactivated_at", "is_staff", "is_superuser")},
        ),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    list_display = ["email", "first_name", "last_name", "role", "is_active"]
    list_filter = ["role", "is_active", "is_staff"]
    search_fields = ["email", "first_name", "last_name"]
    ordering = ["email"]
    readonly_fields = ["deactivated_at"]
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "first_name",
                    "last_name",
                    "role",
                    "password1",
                    "password2",
                ),
            },
        ),
    )


class RolePermissionInline(admin.TabularInline):
    model = RolePermission
    extra = 0


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ["code", "name"]
    inlines = [RolePermissionInline]


@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "module"]
    list_filter = ["module"]
    search_fields = ["code", "name"]


class DelegationPermissionInline(admin.TabularInline):
    model = DelegationPermission
    extra = 0


@admin.register(Delegation)
class DelegationAdmin(admin.ModelAdmin):
    list_display = ["granted_by", "granted_to", "start_date", "end_date", "is_active"]
    list_filter = ["is_active"]
    inlines = [DelegationPermissionInline]


@admin.register(OTP)
class OTPAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "code",
        "is_used",
        "created_at",
    )

    list_filter = (
        "is_used",
        "created_at",
    )

    search_fields = (
        "user__email",
        "code",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )
