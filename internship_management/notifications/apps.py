from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class NotificationsConfig(AppConfig):
    name = "internship_management.notifications"
    verbose_name = _("Notifications")

    def ready(self):
        from . import signals  # noqa: F401, PLC0415
