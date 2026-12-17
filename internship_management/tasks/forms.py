from django import forms
from django.utils.translation import gettext_lazy as _

from utils.enum import DeadlineDecision

from .models import Task

INPUT = {"class": "auth-input"}
DT = {"class": "auth-input", "type": "datetime-local"}


class TaskForm(forms.ModelForm):
    assignee = forms.ModelChoiceField(
        label=_("Assign to"),
        queryset=None,
        required=False,
        widget=forms.Select(attrs=INPUT),
    )

    class Meta:
        model = Task
        fields = ("title", "description", "weight", "validator")
        widgets = {
            "title": forms.TextInput(attrs=INPUT),
            "description": forms.Textarea(attrs={**INPUT, "rows": 4}),
            "weight": forms.NumberInput(attrs={**INPUT, "min": 1, "max": 10}),
            "validator": forms.Select(attrs=INPUT),
        }
        help_texts = {"validator": _("The person who reviews and validates the work.")}

    def __init__(self, *args, assignees=None, validators=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assignee"].queryset = assignees
        self.fields["validator"].queryset = validators

    def clean_weight(self):
        weight = self.cleaned_data["weight"]
        if not 1 <= weight <= 10:  # noqa: PLR2004
            raise forms.ValidationError(_("Choose a weight from 1 to 10."))
        return weight


class AssignForm(forms.Form):
    assignee = forms.ModelChoiceField(
        label=_("Person"), queryset=None, widget=forms.Select(attrs=INPUT)
    )

    def __init__(self, *args, assignees=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assignee"].queryset = assignees


class ProposalForm(forms.Form):
    deadline = forms.DateTimeField(
        label=_("Deadline"), required=False, widget=forms.DateTimeInput(attrs=DT)
    )
    hours = forms.IntegerField(
        label=_("Or duration (hours)"),
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs=INPUT),
    )
    justification = forms.CharField(
        label=_("Justification"),
        required=False,
        widget=forms.Textarea(attrs={**INPUT, "rows": 2}),
    )

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("deadline") and not cleaned.get("hours"):
            raise forms.ValidationError(_("Give a deadline or a duration in hours."))
        return cleaned


class ProposalDecisionForm(forms.Form):
    decision = forms.ChoiceField(
        label=_("Decision"),
        choices=[
            c for c in DeadlineDecision.choices if c[0] != DeadlineDecision.PENDING
        ],
        widget=forms.Select(attrs=INPUT),
    )
    deadline = forms.DateTimeField(
        label=_("Decided deadline (if modified)"),
        required=False,
        widget=forms.DateTimeInput(attrs=DT),
    )
    comment = forms.CharField(
        label=_("Comment"), required=False, widget=forms.TextInput(attrs=INPUT)
    )


class DeadlineForm(forms.Form):
    deadline = forms.DateTimeField(
        label=_("New deadline"), widget=forms.DateTimeInput(attrs=DT)
    )
    comment = forms.CharField(
        label=_("Reason"), required=False, widget=forms.TextInput(attrs=INPUT)
    )


class ProgressForm(forms.Form):
    percent = forms.IntegerField(
        label=_("Progress (%)"),
        min_value=0,
        max_value=100,
        widget=forms.NumberInput(attrs={**INPUT, "step": 5}),
    )


class CommentForm(forms.Form):
    text = forms.CharField(
        label=_("Comment"),
        required=False,
        widget=forms.Textarea(attrs={**INPUT, "rows": 2}),
    )


class SubmitForm(forms.Form):
    text = forms.CharField(label=_("Comment"), required=False, widget=forms.Textarea(attrs={**INPUT, "rows": 2}))
    attachment = forms.FileField(label=_("Attachment"), required=False, widget=forms.ClearableFileInput(attrs=INPUT))


class ReasonForm(forms.Form):
    text = forms.CharField(
        label=_("Reason"), widget=forms.Textarea(attrs={**INPUT, "rows": 2})
    )


class ReviewForm(forms.Form):
    decision = forms.ChoiceField(
        label=_("Decision"),
        choices=[("validate", _("Validate")), ("reject", _("Reject"))],
        widget=forms.Select(attrs=INPUT),
    )
    reason = forms.CharField(
        label=_("Reason for corrections (if rejected)"),
        required=False,
        widget=forms.Textarea(attrs={**INPUT, "rows": 2}),
    )


class ReopenDecisionForm(forms.Form):
    decision = forms.ChoiceField(
        label=_("Decision"),
        choices=[("approve", _("Reopen the task")), ("refuse", _("Refuse"))],
        widget=forms.Select(attrs=INPUT),
    )
    comment = forms.CharField(
        label=_("Comment"), required=False, widget=forms.TextInput(attrs=INPUT)
    )
