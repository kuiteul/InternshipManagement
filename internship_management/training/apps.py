from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class TrainingConfig(AppConfig):
    name = "internship_management.training"
    verbose_name = _("Intern training")
