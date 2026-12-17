from django import forms
from django.utils.translation import gettext_lazy as _

from utils.enum import AttendanceStatus

INPUT = {"class": "auth-input"}


class RecordForm(forms.Form):
    status = forms.ChoiceField(
        label=_("Status"),
        choices=AttendanceStatus.choices,
        widget=forms.Select(attrs=INPUT),
    )
    check_in = forms.TimeField(
        label=_("Check in"),
        required=False,
        widget=forms.TimeInput(attrs={**INPUT, "type": "time"}, format="%H:%M"),
    )
    check_out = forms.TimeField(
        label=_("Check out"),
        required=False,
        widget=forms.TimeInput(attrs={**INPUT, "type": "time"}, format="%H:%M"),
    )

    def clean(self):
        data = super().clean()
        check_in, check_out = data.get("check_in"), data.get("check_out")
        if data.get("status") == AttendanceStatus.ABSENT:
            data["check_in"] = data["check_out"] = None
        elif check_in and check_out and check_out <= check_in:
            raise forms.ValidationError(_("Check-out must come after check-in."))
        return data
