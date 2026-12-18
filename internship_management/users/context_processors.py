def account_role(request):
    """Expose the signed-in user's dashboard space and role name to templates.

    `role` picks the dashboard navigation; views may still override it.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    from .views import dashboard_space  # noqa: PLC0415

    return {
        "role": dashboard_space(user),
        "role_label": user.role.get_code_display(),
        "unread_notifications": user.notifications.unread().count(),
    }
