from django import forms
from django.utils.translation import gettext_lazy as _

from internship_management.users.models import User
from utils.enum import EnrollmentStatus
from utils.enum import FeedbackSticker
from utils.enum import RoleCode

from .models import Assignment
from .models import Document
from .models import Group
from .models import Module
from .models import Speciality
from .models import TrainingProgram

INPUT = {"class": "auth-input"}
AREA = {"class": "auth-input", "rows": 4}
DATE = {"class": "auth-input", "type": "date"}


class SpecialityForm(forms.ModelForm):
    class Meta:
        model = Speciality
        fields = ("department", "name", "description", "is_active")
        widgets = {
            "department": forms.Select(attrs=INPUT),
            "name": forms.TextInput(attrs=INPUT),
            "description": forms.Textarea(attrs=AREA),
        }

    def __init__(self, *args, departments=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = departments


class GroupForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ("speciality", "name", "description", "created_on", "is_active")
        widgets = {
            "speciality": forms.Select(attrs=INPUT),
            "name": forms.TextInput(attrs=INPUT),
            "description": forms.Textarea(attrs=AREA),
            "created_on": forms.DateInput(attrs=DATE, format="%Y-%m-%d"),
        }

    def __init__(self, *args, specialities=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["speciality"].queryset = specialities


class EnrollForm(forms.Form):
    intern = forms.ModelChoiceField(
        label=_("Intern"),
        queryset=User.objects.none(),
        widget=forms.Select(attrs=INPUT),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["intern"].queryset = (
            User.objects.filter(is_active=True, role__code=RoleCode.INTERN)
            .exclude(
                enrollments__status=EnrollmentStatus.ACTIVE,
                enrollments__is_deleted=False,
            )
            .order_by("first_name", "last_name")
        )


class EndEnrollmentForm(forms.Form):
    status = forms.ChoiceField(
        label=_("Outcome"),
        choices=[
            (EnrollmentStatus.COMPLETED, EnrollmentStatus.COMPLETED.label),
            (EnrollmentStatus.WITHDRAWN, EnrollmentStatus.WITHDRAWN.label),
        ],
        widget=forms.Select(attrs=INPUT),
    )


class SupervisorForm(forms.Form):
    supervisor = forms.ModelChoiceField(
        label=_("Supervisor"),
        queryset=User.objects.none(),
        widget=forms.Select(attrs=INPUT),
    )

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        candidates = User.objects.filter(
            is_active=True,
            role__code__in=[
                RoleCode.DEPARTMENT_MANAGER,
                RoleCode.EMPLOYEE,
                RoleCode.COMPANY_MANAGER,
            ],
        ).exclude(supervisions__group=group, supervisions__is_active=True)
        self.fields["supervisor"].queryset = candidates.order_by(
            "first_name",
            "last_name",
        )


class ProgramForm(forms.ModelForm):
    class Meta:
        model = TrainingProgram
        fields = ("title", "description", "start_date", "end_date")
        widgets = {
            "title": forms.TextInput(attrs=INPUT),
            "description": forms.Textarea(attrs=AREA),
            "start_date": forms.DateInput(attrs=DATE, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs=DATE, format="%Y-%m-%d"),
        }


class ModuleForm(forms.ModelForm):
    class Meta:
        model = Module
        fields = ("title", "description")
        widgets = {
            "title": forms.TextInput(attrs=INPUT),
            "description": forms.Textarea(attrs=AREA),
        }


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ("title", "content", "file")
        widgets = {
            "title": forms.TextInput(attrs=INPUT),
            "content": forms.Textarea(attrs={**AREA, "rows": 8}),
            "file": forms.ClearableFileInput(attrs=INPUT),
        }


class AssignmentForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ("title", "instructions", "file", "due_date")
        widgets = {
            "title": forms.TextInput(attrs=INPUT),
            "instructions": forms.Textarea(attrs={**AREA, "rows": 6}),
            "file": forms.ClearableFileInput(attrs=INPUT),
            "due_date": forms.DateTimeInput(
                attrs={**INPUT, "type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
        }


class SubmissionForm(forms.Form):
    file = forms.FileField(
        label=_("File"),
        required=False,
        widget=forms.ClearableFileInput(attrs=INPUT),
    )
    link = forms.URLField(
        label=_("Link"),
        required=False,
        widget=forms.URLInput(attrs=INPUT),
    )
    comment = forms.CharField(
        label=_("Comment"),
        required=False,
        widget=forms.Textarea(attrs={**AREA, "rows": 2}),
    )

    def clean_file(self):
        from internship_management.discussions.models import validate_upload

        upload = self.cleaned_data.get("file")
        if upload:
            validate_upload(upload)
        return upload

    def clean(self):
        data = super().clean()
        if not data.get("file") and not data.get("link"):
            raise forms.ValidationError(_("Attach a file or give a link."))
        return data


class ReviewForm(forms.Form):
    decision = forms.ChoiceField(
        label=_("Decision"),
        choices=[("validate", _("Validate")), ("reject", _("Ask for changes"))],
        widget=forms.Select(attrs=INPUT),
    )
    sticker = forms.ChoiceField(
        label=_("Sticker"),
        choices=[("", "—"), *FeedbackSticker.choices],
        required=False,
        widget=forms.Select(attrs=INPUT),
    )
    comment = forms.CharField(
        label=_("Comment"),
        required=False,
        widget=forms.Textarea(attrs={**AREA, "rows": 2}),
    )
