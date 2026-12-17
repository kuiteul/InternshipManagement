from django.core.exceptions import ValidationError
from django.db import models
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel
from utils.enum import InvitationStatus
from utils.enum import MembershipStatus
from utils.enum import RoleCode

class Speciality(BaseModel):
    name = models.CharField(
        _("name"),
        max_length=150,
        unique=True,
    )

    description = models.TextField(
        _("description"),
        blank=True,
    )

    slug = models.SlugField(
        _("slug"),
        max_length=150,
        unique=True,
    )
    is_active = models.BooleanField(
        _("active"),
        blank=True,
        default=True,
    )


    class Meta:
        verbose_name = _("speciality")
        verbose_name_plural = _("specialities")
        ordering = ["name"]

    def __str__(self):
        return self.name


class Group(BaseModel):
    speciality = models.ForeignKey(
        Speciality,
        on_delete=models.PROTECT,
        related_name="groups",
        verbose_name=_("speciality"),
    )

    name = models.CharField(
        _("name"),
        max_length=150,
    )

    date_creation = models.DateField(
        _("date of creation"),
        auto_now_add=True,
    )

    description = models.TextField(
            _("description"),
            blank=True,
        )

    is_active = models.BooleanField(
            _("active"),
            blank=True,
            default=True,
        )
    

    class Meta:
        verbose_name = _("group")
        verbose_name_plural = _("groups")
        ordering = ["name"]

        constraints = [
            models.UniqueConstraint(
                fields=["speciality", "name"],
                name="unique_group_per_speciality",
            ),
        ]

    def __str__(self):
        return f"{self.speciality.name} - {self.name}"


class Invitation(BaseModel):
    email = models.EmailField(
        _("email"),
    )

    role = models.ForeignKey(
        "users.Role",
        on_delete=models.PROTECT,
        related_name="invitations",
        verbose_name=_("role"),
    )

    invited_by = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="sent_invitations",
        verbose_name=_("invited by"),
    )

    token = models.CharField(
        _("token"),
        max_length=255,
        unique=True,
    )

    status = models.CharField(
        _("status"),
        max_length=20,
        choices=InvitationStatus.choices,
        default=InvitationStatus.PENDING,
    )

    accepted_at = models.DateTimeField(
        _("accepted at"),
        null=True,
        blank=True,
    )

    expired_at =  models.DateTimeField(
        _("expired at"),
        null=True,
        blank=True,
    )


    class Meta:
        verbose_name = _("invitation")
        verbose_name_plural = _("invitations")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.email} - {self.role}"


class InternEnrollment(BaseModel):
    intern = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="enrollments",
        verbose_name=_("intern"),
    )

    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="enrollments",
        verbose_name=_("group"),
    )

    is_active = models.BooleanField(
        _("active"),
        default=True,
    )

    Status = models.CharField(
        _("status"),
        max_length=20,
        default="ACTIVE",
    )

    class Meta:
        verbose_name = _("intern enrollment")
        verbose_name_plural = _("intern enrollments")

        constraints = [
            models.UniqueConstraint(
                fields=["intern", "group"],
                name="unique_intern_group_enrollment",
            ),
        ]

    def __str__(self):
        return f"{self.intern} - {self.group}"


class Supervision(BaseModel):
    supervisor = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="supervisions",
        verbose_name=_("supervisor"),
    )

    group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="supervisions",
        verbose_name=_("group"),
    )

    start_date = models.DateField(_("start date"), null=True, blank=True)
    end_date = models.DateField(_("end date"), null=True, blank=True)
    is_active = models.BooleanField(
        _("active"),
        default=True,
    )

    class Meta:
        verbose_name = _("supervision")
        verbose_name_plural = _("supervisions")

        constraints = [
            models.UniqueConstraint(
                fields=["supervisor", "group"],
                name="unique_supervisor_group",
            ),
        ]

    def __str__(self):
        return f"{self.supervisor} - {self.group}"


class Department(BaseModel):
    """A unit of the company (FR-008 to FR-010). Deactivated, never deleted."""

    manager = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="managed_departments",
        verbose_name=_("manager"),
    )
    name = models.CharField(_("name"), max_length=150)
    code = models.CharField(_("code"), max_length=30)
    description = models.TextField(_("description"), blank=True, default="")
    is_active = models.BooleanField(_("active"), default=True)
    manager_since = models.DateField(_("manager since"), null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "departments"
        verbose_name = _("department")
        verbose_name_plural = _("departments")
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["name"],
                condition=Q(is_deleted=False),
                name="departments_name_unique",
            ),
            models.UniqueConstraint(
                fields=["code"],
                condition=Q(is_deleted=False),
                name="departments_code_unique",
            ),
            models.CheckConstraint(
                condition=Q(manager__isnull=True, manager_since__isnull=True)
                | Q(manager__isnull=False, manager_since__isnull=False),
                name="departments_manager_since",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        from django.urls import reverse  # noqa: PLC0415

        return reverse("departments:detail", kwargs={"department_id": self.pk})

    def appoint_manager(self, user, by=None) -> None:
        """FR-010: one manager per department; the appointee must hold a manager role."""
        if user is not None and user.role.code not in (
            RoleCode.DEPARTMENT_MANAGER,
            RoleCode.COMPANY_MANAGER,
        ):
            raise ValidationError(
                _("Only a user with the department manager role can manage a department."),
            )
        if user is not None and not user.is_active:
            raise ValidationError(_("A deactivated user cannot manage a department."))
        self.manager = user
        self.manager_since = timezone.localdate() if user else None
        self.updated_by = by
        self.save(update_fields=["manager", "manager_since", "updated_by", "updated_at"])

    def deactivate(self, by=None) -> None:
        self.is_active = False
        self.updated_by = by
        self.save(update_fields=["is_active", "updated_by", "updated_at"])

    def reactivate(self, by=None) -> None:
        self.is_active = True
        self.updated_by = by
        self.save(update_fields=["is_active", "updated_by", "updated_at"])


class Membership(BaseModel):
    """A user's place in a department (FR-011, FR-012).

    A user can belong to several departments and has exactly one active
    primary membership. Joining a department records who approved it and when.
    """

    user = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        related_name="memberships",
        verbose_name=_("user"),
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="memberships",
        verbose_name=_("department"),
    )
    approved_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_memberships",
        verbose_name=_("approved by"),
    )
    is_primary = models.BooleanField(_("primary department"), default=False)
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=MembershipStatus.choices,
        default=MembershipStatus.PENDING,
    )
    requested_on = models.DateField(_("requested on"), default=timezone.localdate)
    approved_at = models.DateTimeField(_("approved at"), null=True, blank=True)
    joined_on = models.DateField(_("joined on"), null=True, blank=True)
    left_on = models.DateField(_("left on"), null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "memberships"
        verbose_name = _("membership")
        verbose_name_plural = _("memberships")
        constraints = [
            models.CheckConstraint(
                condition=~Q(status=MembershipStatus.APPROVED) | Q(approved_at__isnull=False),
                name="memberships_approved_at",
            ),
            models.CheckConstraint(
                condition=Q(left_on__isnull=True)
                | Q(joined_on__isnull=True)
                | Q(left_on__gte=models.F("joined_on")),
                name="memberships_dates_ordered",
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(is_primary=True, status=MembershipStatus.APPROVED, is_deleted=False),
                name="memberships_one_primary",
            ),
            models.UniqueConstraint(
                fields=["user", "department"],
                condition=Q(
                    status__in=[MembershipStatus.PENDING, MembershipStatus.APPROVED],
                    is_deleted=False,
                ),
                name="memberships_one_open_per_department",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} - {self.department}"

    @property
    def is_open(self) -> bool:
        return self.status in (MembershipStatus.PENDING, MembershipStatus.APPROVED)

    @classmethod
    def primary_for(cls, user):
        return cls.objects.filter(
            user=user,
            is_primary=True,
            status=MembershipStatus.APPROVED,
        ).first()

    @transaction.atomic
    def approve(self, by) -> None:
        if self.status != MembershipStatus.PENDING:
            raise ValidationError(_("Only a pending membership can be approved."))
        if not self.department.is_active:
            raise ValidationError(_("This department is deactivated."))
        self.status = MembershipStatus.APPROVED
        self.approved_by = by
        self.approved_at = timezone.now()
        self.joined_on = timezone.localdate()
        # The first approved department becomes the primary one.
        self.is_primary = Membership.primary_for(self.user) is None
        self.updated_by = by
        self.save()

    def reject(self, by) -> None:
        if self.status != MembershipStatus.PENDING:
            raise ValidationError(_("Only a pending membership can be rejected."))
        self.status = MembershipStatus.REJECTED
        self.updated_by = by
        self.save(update_fields=["status", "updated_by", "updated_at"])

    @transaction.atomic
    def make_primary(self, by=None) -> None:
        if self.status != MembershipStatus.APPROVED:
            raise ValidationError(_("Only an approved membership can be primary."))
        Membership.objects.filter(user=self.user, is_primary=True).exclude(pk=self.pk).update(
            is_primary=False,
        )
        self.is_primary = True
        self.updated_by = by
        self.save(update_fields=["is_primary", "updated_by", "updated_at"])

    def end(self, by=None) -> None:
        """The user leaves the department. A primary membership must be moved first."""
        if self.status != MembershipStatus.APPROVED:
            raise ValidationError(_("Only an approved membership can end."))
        others = Membership.objects.filter(
            user=self.user,
            status=MembershipStatus.APPROVED,
        ).exclude(pk=self.pk)
        if self.is_primary and others.exists():
            raise ValidationError(
                _("Choose another primary department before leaving this one."),
            )
        self.status = MembershipStatus.ENDED
        self.is_primary = False
        self.left_on = timezone.localdate()
        self.updated_by = by
        self.save(update_fields=["status", "is_primary", "left_on", "updated_by", "updated_at"])
