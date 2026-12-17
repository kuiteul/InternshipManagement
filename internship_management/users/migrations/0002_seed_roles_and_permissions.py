"""Seed the four standard roles (FR-005) and the permission catalogue (FR-006).

The catalogue is the starting point agreed for the defence build; a company
manager can adjust role permissions in the admin afterwards.
"""

from django.db import migrations

PERMISSIONS = [
    # code, name, module
    ("user.invite", "Invite users", "accounts"),
    ("user.assign_role", "Assign standard roles", "accounts"),
    ("user.deactivate", "Deactivate accounts", "accounts"),
    ("delegation.manage", "Delegate permissions to an assistant", "accounts"),
    ("department.create", "Create departments", "departments"),
    ("department.update", "Update departments", "departments"),
    ("department.deactivate", "Deactivate departments", "departments"),
    ("department.appoint_manager", "Appoint department managers", "departments"),
    ("membership.approve", "Approve department memberships", "departments"),
    ("project.create", "Create projects", "projects"),
    ("project.update", "Update projects", "projects"),
    ("project.archive", "Archive projects", "projects"),
    ("project.manage_participants", "Manage project participants", "projects"),
    ("task.create", "Create tasks", "tasks"),
    ("task.assign", "Assign tasks", "tasks"),
    ("task.confirm_deadline", "Confirm proposed deadlines", "tasks"),
    ("task.validate", "Validate submitted work", "tasks"),
    ("task.reopen", "Reopen completed tasks", "tasks"),
    ("report.submit", "Submit daily reports", "reports"),
    ("report.review", "Review received reports", "reports"),
    ("training.manage", "Manage training programs", "training"),
    ("training.supervise", "Supervise intern groups", "training"),
    ("attendance.record", "Record attendance", "training"),
]

ALL = [code for code, _, _ in PERMISSIONS]

ROLES = {
    "COMPANY_MANAGER": (
        "Company manager",
        "Company-wide business administration.",
        ALL,
    ),
    "DEPARTMENT_MANAGER": (
        "Department manager",
        "Manages the departments they are appointed to.",
        [
            "user.invite",
            "delegation.manage",
            "department.update",
            "membership.approve",
            "project.create",
            "project.update",
            "project.archive",
            "project.manage_participants",
            "task.create",
            "task.assign",
            "task.confirm_deadline",
            "task.validate",
            "task.reopen",
            "report.submit",
            "report.review",
            "training.manage",
            "training.supervise",
            "attendance.record",
        ],
    ),
    "EMPLOYEE": (
        "Employee",
        "Works on the projects and tasks they take part in.",
        ["report.submit", "training.supervise", "attendance.record"],
    ),
    "INTERN": (
        "Intern",
        "Follows a training program and works on assigned tasks.",
        ["report.submit"],
    ),
}


def seed(apps, schema_editor):
    Permission = apps.get_model("users", "Permission")
    Role = apps.get_model("users", "Role")
    by_code = {}
    for code, name, module in PERMISSIONS:
        by_code[code], _ = Permission.objects.update_or_create(
            code=code,
            defaults={"name": name, "module": module},
        )
    for code, (name, description, permission_codes) in ROLES.items():
        role, _ = Role.objects.update_or_create(
            code=code,
            defaults={"name": name, "description": description},
        )
        role.permissions.set([by_code[c] for c in permission_codes])


def unseed(apps, schema_editor):
    apps.get_model("users", "Role").objects.filter(code__in=ROLES).delete()
    apps.get_model("users", "Permission").objects.filter(code__in=ALL).delete()


class Migration(migrations.Migration):
    dependencies = [("users", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
