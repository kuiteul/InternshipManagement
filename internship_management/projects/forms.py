from django import forms
from django.utils.translation import gettext_lazy as _

from internship_management.users.models import User
from utils.enum import ProjectRole
from utils.enum import ProjectStatus

from .models import Project

INPUT = {"class": "auth-input"}


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = (
            "title",
            "objectives",
            "description",
            "priority",
            "start_date",
            "target_end_date",
            "departments",
            "coordinator",
        )
        widgets = {
            "title": forms.TextInput(attrs=INPUT),
            "objectives": forms.Textarea(attrs={**INPUT, "rows": 3}),
            "description": forms.Textarea(attrs={**INPUT, "rows": 4}),
            "priority": forms.Select(attrs=INPUT),
            "start_date": forms.DateInput(
                attrs={**INPUT, "type": "date"}, format="%Y-%m-%d"
            ),
            "target_end_date": forms.DateInput(
                attrs={**INPUT, "type": "date"},
                format="%Y-%m-%d",
            ),
            "departments": forms.SelectMultiple(attrs={**INPUT, "size": 5}),
            "coordinator": forms.Select(attrs=INPUT),
        }

    def __init__(self, *args, departments=None, **kwargs):
        super().__init__(*args, **kwargs)
        if departments is not None:
            self.fields["departments"].queryset = departments
        self.fields["coordinator"].queryset = User.objects.filter(
            is_active=True
        ).order_by(
            "last_name",
            "first_name",
        )
        self.fields["coordinator"].required = False

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("target_end_date")
        if start and end and end < start:
            self.add_error(
                "target_end_date", _("The target end date must follow the start date.")
            )
        return cleaned


class ParticipantForm(forms.Form):
    user = forms.ModelChoiceField(
        label=_("Person"),
        queryset=User.objects.none(),
        widget=forms.Select(attrs=INPUT),
    )
    project_role = forms.ChoiceField(
        label=_("Role in the project"),
        choices=ProjectRole.choices,
        initial=ProjectRole.MEMBER,
        widget=forms.Select(attrs=INPUT),
    )

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        current = project.participations.filter(left_on__isnull=True).values("user")
        self.fields["user"].queryset = (
            User.objects.filter(is_active=True)
            .exclude(pk__in=current)
            .order_by("last_name")
        )


class ProjectStatusForm(forms.Form):
    status = forms.ChoiceField(
        label=_("Status"),
        choices=ProjectStatus.choices,
        widget=forms.Select(attrs=INPUT),
    )
