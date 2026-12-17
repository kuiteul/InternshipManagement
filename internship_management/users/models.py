"""Accounts and access control (FR-001 to FR-007).

`User` holds exactly one standard `Role`. A role grants `Permission`s, and a
manager can delegate some of the permissions they hold to another user through
a `Delegation`, optionally limited in time (and, later, to one department).
"""

from __future__ import annotations

import secrets
import uuid
from datetime import timedelta
from typing import ClassVar

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from phonenumber_field.modelfields import PhoneNumberField

from core.models import BaseModel
from utils.enum import PermissionModule
from utils.enum import RoleCode

from .managers import UserManager


class Permission(models.Model):
    """A business permission, such as `project.create` or `user.deactivate`."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=100, unique=True)
    name = models.CharField(_("name"), max_length=150)
    module = models.CharField(
        _("module"), max_length=30, choices=PermissionModule.choices,
    )

    class Meta:
        db_table = "permissions"
        verbose_name = _("permission")
        verbose_name_plural = _("permissions")
        ordering = ["module", "code"]

    def __str__(self) -> str:
        return self.code


class Role(models.Model):
    """One of the four standard roles (FR-005)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(
        _("code"), max_length=30, unique=True, choices=RoleCode.choices,
    )
    name = models.CharField(_("name"), max_length=100)
    description = models.TextField(_("description"), blank=True, default="")
    permissions = models.ManyToManyField(
        Permission,
        through="RolePermission",
        related_name="roles",
        blank=True,
        verbose_name=_("permissions"),
    )

    class Meta:
        db_table = "roles"
        verbose_name = _("role")
        verbose_name_plural = _("roles")
        ordering = ["code"]
        constraints = [
            models.CheckConstraint(
                condition=Q(code__in=RoleCode.values),
                name="roles_code_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def get(cls, code: str) -> Role:
        return cls.objects.get(code=code)


class RolePermission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE)

    class Meta:
        db_table = "role_permissions"
        constraints = [
            models.UniqueConstraint(
                fields=["role", "permission"], name="role_permissions_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.role} - {self.permission}"


class User(AbstractUser):
    """A person of the company. Interns are users with the INTERN role."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None  # type: ignore[assignment]
    email = models.EmailField(_("email address"), unique=True)
    first_name = models.CharField(_("first name"), max_length=100)
    last_name = models.CharField(_("last name"), max_length=100)
    phone_number = PhoneNumberField(_("phone number"), blank=True)
    job_title = models.CharField(_("job title"), max_length=100, blank=True)
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name="users",
        verbose_name=_("role"),
    )
    deactivated_at = models.DateTimeField(_("deactivated at"), null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = ["first_name", "last_name"]

    objects: ClassVar[UserManager] = UserManager()

    class Meta:
        db_table = "users"
        verbose_name = _("user")
        verbose_name_plural = _("users")
        constraints = [
            # FR-007: an account is inactive exactly when it has been deactivated.
            # Signup keeps accounts inactive until the email code is confirmed, so
            # the rule only applies one way: deactivated implies inactive.
            models.CheckConstraint(
                condition=Q(deactivated_at__isnull=True) | Q(is_active=False),
                name="users_deactivated_inactive",
            ),
        ]

    def __str__(self) -> str:
        return self.get_full_name() or self.email

    def get_absolute_url(self) -> str:
        return reverse("users:detail", kwargs={"pk": self.id})

    @property
    def role_code(self) -> str:
        return self.role.code

    def deactivate(self, by: User | None = None) -> None:
        """FR-007: block access but keep every record linked to the user."""
        self.is_active = False
        self.deactivated_at = timezone.now()
        self.save(update_fields=["is_active", "deactivated_at"])

    def reactivate(self) -> None:
        self.is_active = True
        self.deactivated_at = None
        self.save(update_fields=["is_active", "deactivated_at"])

    # Access control (FR-006) ------------------------------------------------

    def role_permission_codes(self) -> set[str]:
        return set(self.role.permissions.values_list("code", flat=True))

    def active_delegations(self, on=None):
        on = on or timezone.localdate()
        return self.delegations_received.filter(
            is_active=True,
            revoked_at__isnull=True,
            start_date__lte=on,
        ).filter(Q(end_date__isnull=True) | Q(end_date__gte=on))

    def permission_codes(self, department=None) -> set[str]:
        """Codes from the role plus every active delegation.

        With `department`, only what applies there counts: a department
        manager's role permissions apply in the departments they manage, and a
        delegation applies company-wide or in its own department.
        """
        if not self.is_active:
            return set()
        codes: set[str] = set()
        if (
            department is None
            or self.role.code != RoleCode.DEPARTMENT_MANAGER
            or department.manager_id == self.id
        ):
            codes = self.role_permission_codes()
        delegations = self.active_delegations()
        if department is not None:
            delegations = delegations.filter(
                Q(department__isnull=True) | Q(department=department),
            )
        codes |= set(
            Permission.objects.filter(
                delegations__in=delegations,
            ).values_list("code", flat=True),
        )
        return codes

    def has_access(self, code: str, department=None) -> bool:
        """Whether the user may perform the business action `code`.

        Pass `department` when the action targets one department (FR-006).
        Superusers keep full access for platform administration.
        """
        if not self.is_active:
            return False
        if self.is_superuser:
            return True
        return code in self.permission_codes(department=department)


class Delegation(BaseModel):
    """A manager lends some of their permissions to an assistant (NFR access)."""

    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="delegations_given",
        verbose_name=_("granted by"),
    )
    granted_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="delegations_received",
        verbose_name=_("granted to"),
    )
    department = models.ForeignKey(
        "organization.Department",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="delegations",
        verbose_name=_("department"),
        help_text=_("Leave empty for a company-wide delegation."),
    )
    permissions = models.ManyToManyField(
        Permission,
        through="DelegationPermission",
        related_name="delegations",
        verbose_name=_("permissions"),
    )
    start_date = models.DateField(_("start date"), default=timezone.localdate)
    end_date = models.DateField(_("end date"), null=True, blank=True)
    granted_at = models.DateTimeField(_("granted at"), default=timezone.now)
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta(BaseModel.Meta):
        db_table = "delegations"
        verbose_name = _("delegation")
        verbose_name_plural = _("delegations")
        constraints = [
            models.CheckConstraint(
                condition=~Q(granted_by=models.F("granted_to")),
                name="delegations_not_self",
            ),
            models.CheckConstraint(
                condition=Q(end_date__isnull=True)
                | Q(end_date__gte=models.F("start_date")),
                name="delegations_dates_ordered",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.granted_by} -> {self.granted_to}"

    def clean(self) -> None:
        if self.granted_by_id and self.granted_by_id == self.granted_to_id:
            raise ValidationError(_("A user cannot delegate to themselves."))

    def grant(self, permissions) -> None:
        """Attach permissions, refusing any the granter does not hold."""
        permissions = list(permissions)
        held = (
            None
            if self.granted_by.is_superuser
            else self.granted_by.permission_codes(department=self.department)
        )
        if held is not None:
            missing = sorted(p.code for p in permissions if p.code not in held)
            if missing:
                raise ValidationError(
                    _("You cannot delegate permissions you do not hold: %(codes)s"),
                    params={"codes": ", ".join(missing)},
                )
        self.permissions.add(*permissions)

    def revoke(self, by: User | None = None) -> None:
        self.is_active = False
        self.revoked_at = timezone.now()
        self.updated_by = by
        self.save(update_fields=["is_active", "revoked_at", "updated_by", "updated_at"])


class DelegationPermission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    delegation = models.ForeignKey(Delegation, on_delete=models.CASCADE)
    permission = models.ForeignKey(Permission, on_delete=models.PROTECT)

    class Meta:
        db_table = "delegation_permissions"
        constraints = [
            models.UniqueConstraint(
                fields=["delegation", "permission"],
                name="delegation_permissions_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.delegation} - {self.permission}"


class OTP(models.Model):  # noqa: DJ008
    """One-time email verification code for a newly registered user."""

    code = models.CharField(_("code"), max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_used = models.BooleanField(_("used"), default=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="otps",
        verbose_name=_("user"),
    )

    @staticmethod
    def generate_code() -> str:
        return f"{secrets.randbelow(1_000_000):06d}"

    def is_valid(self) -> bool:
        return not self.is_used and timezone.now() <= self.created_at + timedelta(
            minutes=5,
        )
