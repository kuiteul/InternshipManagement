from .models import Notification


def notify(recipient, type, title, message="", link="", actor=None):  # noqa: A002
    """Create one notification, unless there is nobody to tell or it is the actor."""
    if recipient is None or not recipient.is_active:
        return None
    if actor is not None and recipient.pk == actor.pk:
        return None
    return Notification.objects.create(
        recipient=recipient,
        type=type,
        title=str(title)[:200],
        message=str(message or title),
        link=str(link)[:300],
    )
