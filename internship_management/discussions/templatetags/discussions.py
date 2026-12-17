from django import template

from internship_management.discussions.access import can_use_space
from internship_management.discussions.access import mentionable_users
from internship_management.discussions.forms import MessageForm

register = template.Library()


@register.inclusion_tag("discussions/_thread.html", takes_context=True)
def discussion(context, space):
    user = context["request"].user
    allowed = can_use_space(user, space)
    kind = "project" if space.__class__.__name__ == "Project" else "task"
    return {
        "request": context["request"],
        "space": space,
        "kind": kind,
        "allowed": allowed,
        "thread": space.messages.select_related("author").prefetch_related(
            "mentions",
            "attachments",
        )
        if allowed
        else [],
        "form": MessageForm(mentionable=mentionable_users(space)) if allowed else None,
    }
