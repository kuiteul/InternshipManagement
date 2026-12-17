from django import forms
from django.utils.translation import gettext_lazy as _

from internship_management.projects.models import Project
from internship_management.tasks.models import Task
from utils.enum import FeedbackKind

from .models import DailyReport

INPUT = {"class": "auth-input"}
AREA = {"class": "auth-input", "rows": 3}


class DailyReportForm(forms.ModelForm):
    subject = forms.ChoiceField(
        label=_("About"),
        required=False,
        widget=forms.Select(attrs=INPUT),
    )
    attachment = forms.FileField(
        label=_("Attachment"),
        required=False,
        widget=forms.ClearableFileInput(attrs=INPUT),
    )

    class Meta:
        model = DailyReport
        fields = (
            "report_date",
            "completed_activities",
            "reported_progress",
            "challenges",
            "pending_work",
            "next_steps",
            "time_spent_minutes",
        )
        widgets = {
            "report_date": forms.DateInput(
                attrs={**INPUT, "type": "date"},
                format="%Y-%m-%d",
            ),
            "completed_activities": forms.Textarea(attrs=AREA),
            "reported_progress": forms.Textarea(attrs=AREA),
            "challenges": forms.Textarea(attrs=AREA),
            "pending_work": forms.Textarea(attrs=AREA),
            "next_steps": forms.Textarea(attrs=AREA),
            "time_spent_minutes": forms.NumberInput(
                attrs={**INPUT, "min": 0, "max": 1440},
            ),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        tasks = Task.objects.assigned_to(user).open()
        projects = Project.objects.filter(
            participations__user=user,
            participations__left_on__isnull=True,
        ).exclude(status="ARCHIVED")
        choices = [("", _("General report (my department)"))]
        choices += [(f"task:{t.pk}", _("Task: %(t)s") % {"t": t}) for t in tasks]
        choices += [
            (f"project:{p.pk}", _("Project: %(p)s") % {"p": p}) for p in projects
        ]
        self.fields["subject"].choices = choices
        self._subjects = {f"task:{t.pk}": ("task", t) for t in tasks}
        self._subjects.update({f"project:{p.pk}": ("project", p) for p in projects})
        if self.instance.pk:
            if self.instance.task_id:
                self.initial["subject"] = f"task:{self.instance.task_id}"
            elif self.instance.project_id:
                self.initial["subject"] = f"project:{self.instance.project_id}"

    def clean_time_spent_minutes(self):
        value = self.cleaned_data.get("time_spent_minutes")
        if value is not None and not 0 <= value <= 1440:  # noqa: PLR2004
            raise forms.ValidationError(_("Between 0 and 1440 minutes."))
        return value

    def subject_object(self):
        return self._subjects.get(self.cleaned_data.get("subject") or "", (None, None))


class FeedbackForm(forms.Form):
    kind = forms.ChoiceField(
        label=_("Type"),
        choices=FeedbackKind.choices,
        widget=forms.Select(attrs=INPUT),
    )
    message = forms.CharField(label=_("Message"), widget=forms.Textarea(attrs=AREA))
