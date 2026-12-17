from django import forms
from django.utils.translation import gettext_lazy as _

INPUT = {"class": "auth-input"}


class MessageForm(forms.Form):
    body = forms.CharField(
        label=_("Message"),
        widget=forms.Textarea(
            attrs={**INPUT, "rows": 3, "placeholder": _("Write a message…")},
        ),
    )
    mentions = forms.ModelMultipleChoiceField(
        label=_("Mention"),
        queryset=None,
        required=False,
        widget=forms.SelectMultiple(attrs={**INPUT, "size": 3}),
    )
    attachment = forms.FileField(
        label=_("Attachment"),
        required=False,
        widget=forms.ClearableFileInput(attrs=INPUT),
    )

    def __init__(self, *args, mentionable=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["mentions"].queryset = mentionable
