from datetime import timedelta

from django import forms
from django.contrib.auth import password_validation
from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from internship_management.users.models import Role
from utils.enum import RoleCode

from internship_management.users.models import User

from .models import Department
from .models import Invitation


class InvitationForm(forms.ModelForm):
    """Invite a person by email with one standard role (FR-001)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Company managers are created by the platform administrator, not invited.
        self.fields["role"].queryset = Role.objects.exclude(code=RoleCode.COMPANY_MANAGER)

    class Meta:
        model = Invitation
        fields = ("email", "role")
        widgets = {
            "email": forms.EmailInput(
                attrs={
                    "class": "auth-input",
                    "autocomplete": "email",
                    "placeholder": _("recipient@example.com"),
                },
            ),
            "role": forms.Select(attrs={"class": "auth-input"}),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        cutoff = timezone.now() - timedelta(
            days=getattr(settings, "INVITATION_EXPIRY_DAYS", 7),
        )
        if Invitation.objects.filter(
            email__iexact=email,
            status="PENDING",
            created_at__gte=cutoff,
        ).exists():
            raise forms.ValidationError(
                _("A pending invitation already exists for this email address."),
            )
        return email


class InvitationAccountSetupForm(forms.Form):
    """Account credentials for a recipient; the invitation supplies the role."""

    first_name = forms.CharField(
        label=_("First name"),
        max_length=100,
        widget=forms.TextInput(
            attrs={"class": "auth-input", "autocomplete": "given-name"},
        ),
    )
    last_name = forms.CharField(
        label=_("Last name"),
        max_length=100,
        widget=forms.TextInput(
            attrs={"class": "auth-input", "autocomplete": "family-name"},
        ),
    )
    password1 = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": "auth-input", "autocomplete": "new-password"},
        ),
    )
    password2 = forms.CharField(
        label=_("Confirm password"),
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": "auth-input", "autocomplete": "new-password"},
        ),
    )

    def __init__(self, *args, invitation=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.invitation = invitation

    def clean_password1(self):
        password = self.cleaned_data["password1"]
        password_validation.validate_password(password)
        return password

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("password1") != cleaned_data.get("password2"):
            raise forms.ValidationError(_("The passwords do not match."))
        return cleaned_data


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ("name", "code", "description")
        widgets = {
            "name": forms.TextInput(attrs={"class": "auth-input"}),
            "code": forms.TextInput(attrs={"class": "auth-input"}),
            "description": forms.Textarea(attrs={"class": "auth-input", "rows": 4}),
        }

    def _check_unique(self, field, value):
        clash = Department.objects.filter(**{f"{field}__iexact": value})
        if self.instance.pk:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError(_("A department already uses this value."))
        return value

    def clean_name(self):
        return self._check_unique("name", self.cleaned_data["name"].strip())

    def clean_code(self):
        return self._check_unique("code", self.cleaned_data["code"].strip().upper())


class AppointManagerForm(forms.Form):
    manager = forms.ModelChoiceField(
        label=_("Department manager"),
        queryset=User.objects.filter(
            is_active=True,
            role__code__in=[RoleCode.DEPARTMENT_MANAGER, RoleCode.COMPANY_MANAGER],
        ).order_by("last_name", "first_name"),
        required=False,
        empty_label=_("No manager"),
        widget=forms.Select(attrs={"class": "auth-input"}),
    )
