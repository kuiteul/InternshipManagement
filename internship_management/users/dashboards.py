"""What each role sees first when signing in (FR-044 dashboards)."""

from datetime import timedelta

from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from internship_management.attendance.models import Attendance
from internship_management.attendance.models import attendance_rate
from internship_management.organization.models import Invitation
from internship_management.organization.models import Membership
from internship_management.projects.models import Project
from internship_management.reports.models import DailyReport
from internship_management.tasks.models import Task
from internship_management.tasks.models import project_progress
from internship_management.training.models import Assignment
from internship_management.training.models import AssignmentSubmission
from internship_management.training.models import Group
from internship_management.users.models import User
from utils.enum import AssignmentStatus
from utils.enum import DeadlineDecision
from utils.enum import EnrollmentStatus
from utils.enum import MembershipStatus
from utils.enum import ModuleStatus
from utils.enum import ProjectStatus
from utils.enum import ReopenDecision
from utils.enum import ReportStatus
from utils.enum import RoleCode
from utils.enum import SubmissionStatus
from utils.enum import TaskStatus
from utils.enum import TrainingProgramStatus


def stat(label, value, url="", tone="blue"):
    return {"label": label, "value": value, "url": url, "tone": tone}


def panel(title, items, empty, url=""):
    return {"title": title, "items": items, "empty": empty, "url": url}


def item(label, meta="", url="", badge=""):
    return {"label": label, "meta": meta, "url": url, "badge": badge}


def _task_items(tasks, badge=None):
    return [
        item(
            t.title,
            t.project.title
            if t.project_id
            else (t.department.name if t.department_id else ""),
            t.get_absolute_url(),
            badge(t)
            if badge
            else (_("Overdue") if t.is_overdue else t.get_status_display()),
        )
        for t in tasks[:6]
    ]


def _review_badge(task):
    if task.status == TaskStatus.SUBMITTED:
        return task.get_status_display()
    if task.pending_reopen():
        return _("Reopen requested")
    return _("Deadline proposed")


def _company(user):
    projects = Project.objects.exclude(
        status__in=[ProjectStatus.ARCHIVED, ProjectStatus.COMPLETED]
    )
    tasks = Task.objects.select_related("project", "department")
    today = timezone.localdate()
    people = User.objects.filter(is_active=True)
    came = Attendance.objects.filter(work_date=today).exclude(status="ABSENT").count()
    return {
        "headline": _("Company overview"),
        "stats": [
            stat(_("Active projects"), projects.count(), reverse("projects:list")),
            stat(_("Open tasks"), tasks.open().count(), reverse("tasks:list"), "green"),
            stat(
                _("Overdue tasks"),
                tasks.overdue().count(),
                reverse("tasks:list"),
                "red",
            ),
            stat(
                _("Present today"),
                f"{came}/{people.count()}",
                reverse("attendance:sheet"),
                "navy",
            ),
        ],
        "panels": [
            panel(
                _("Projects"),
                [
                    item(
                        p.title,
                        p.get_status_display(),
                        p.get_absolute_url(),
                        f"{project_progress(p)}%",
                    )
                    for p in projects.order_by("target_end_date")[:6]
                ],
                _("No active project."),
                reverse("projects:list"),
            ),
            panel(
                _("Overdue tasks"),
                _task_items(tasks.overdue()),
                _("Nothing is overdue."),
                reverse("tasks:list"),
            ),
            panel(
                _("Pending invitations"),
                [
                    item(
                        i.email,
                        i.role.name,
                        reverse("organization:invitation_detail", args=[i.pk]),
                    )
                    for i in Invitation.objects.filter(status="PENDING").select_related(
                        "role"
                    )[:6]
                ],
                _("No pending invitation."),
                reverse("organization:invitation_list"),
            ),
            panel(
                _("Newest people"),
                [
                    item(u.get_full_name() or u.email, u.role.name)
                    for u in people.order_by("-date_joined")[:6]
                ],
                "",
            ),
        ],
    }


def _staff(user):
    tasks = Task.objects.select_related("project", "department")
    mine = tasks.assigned_to(user).open()
    # Everything that waits on this validator: submitted work, a deadline
    # proposal (FR-025) or a request to reopen (FR-030).
    to_review = (
        tasks.filter(validator=user)
        .filter(
            Q(status=TaskStatus.SUBMITTED)
            | Q(deadline_proposals__decision=DeadlineDecision.PENDING)
            | Q(reopen_requests__decision=ReopenDecision.PENDING)
        )
        .distinct()
    )
    reports = DailyReport.objects.filter(
        recipient=user, status=ReportStatus.SUBMITTED
    ).select_related("author")
    supervised = Group.objects.filter(
        supervisions__supervisor=user, supervisions__is_active=True
    )
    work = AssignmentSubmission.objects.filter(
        status=SubmissionStatus.SUBMITTED,
        assignment__module__program__group__in=supervised,
    ).select_related("intern", "assignment")
    panels = [
        panel(
            _("My tasks"),
            _task_items(mine.order_by("confirmed_deadline")),
            _("No open task."),
            reverse("tasks:list"),
        ),
        panel(
            _("Waiting for my review"),
            _task_items(to_review, badge=_review_badge)
            + [
                item(
                    f"{s.intern} · {s.assignment}",
                    _("Training"),
                    s.assignment.get_absolute_url(),
                )
                for s in work[:6]
            ],
            _("Nothing to review."),
        ),
        panel(
            _("Reports to read"),
            [
                item(
                    str(r.author),
                    r.report_date.strftime("%d/%m"),
                    r.get_absolute_url(),
                    r.get_status_display(),
                )
                for r in reports[:6]
            ],
            _("No new report."),
            reverse("reports:list"),
        ),
    ]
    managed = user.managed_departments.all()
    if managed.exists():
        requests = Membership.objects.filter(
            department__in=managed, status=MembershipStatus.PENDING
        ).select_related(
            "user",
            "department",
        )
        panels.append(
            panel(
                _("Membership requests"),
                [
                    item(
                        str(m.user), m.department.name, m.department.get_absolute_url()
                    )
                    for m in requests[:6]
                ],
                _("No pending request."),
                reverse("departments:list"),
            ),
        )
    elif supervised.exists():
        panels.append(
            panel(
                _("Groups I supervise"),
                [item(str(g), "", g.get_absolute_url()) for g in supervised],
                "",
                reverse("training:home"),
            ),
        )
    return {
        "headline": _("My work"),
        "stats": [
            stat(_("My open tasks"), mine.count(), reverse("tasks:list")),
            stat(_("Overdue"), mine.overdue().count(), reverse("tasks:list"), "red"),
            stat(_("To review"), to_review.count() + work.count(), "", "green"),
            stat(
                _("Reports to read"), reports.count(), reverse("reports:list"), "navy"
            ),
        ],
        "panels": panels,
    }


def _intern(user):
    tasks = (
        Task.objects.select_related("project", "department").assigned_to(user).open()
    )
    enrollment = (
        user.enrollments.filter(status=EnrollmentStatus.ACTIVE)
        .select_related("group")
        .first()
    )
    assignments = Assignment.objects.none()
    if enrollment:
        assignments = Assignment.objects.filter(
            module__program__group=enrollment.group,
            module__program__status__in=[
                TrainingProgramStatus.ACTIVE,
                TrainingProgramStatus.COMPLETED,
            ],
            module__status=ModuleStatus.PUBLISHED,
        ).exclude(status=AssignmentStatus.DRAFT)
    submissions = AssignmentSubmission.objects.filter(
        intern=user, assignment__in=assignments
    )
    validated = submissions.filter(status=SubmissionStatus.VALIDATED).count()
    done_ids = submissions.filter(
        status__in=[SubmissionStatus.SUBMITTED, SubmissionStatus.VALIDATED]
    ).values(
        "assignment_id",
    )
    to_do = (
        assignments.filter(status=AssignmentStatus.PUBLISHED)
        .exclude(pk__in=done_ids)
        .order_by("due_date")
    )
    history = user.attendances.filter(
        work_date__gte=timezone.localdate() - timedelta(days=30)
    )
    total = assignments.count()
    return {
        "headline": _("My internship"),
        "stats": [
            stat(
                _("Training progress"),
                f"{round(validated * 100 / total) if total else 0}%",
                reverse("training:home"),
            ),
            stat(
                _("Assignments to do"), to_do.count(), reverse("training:home"), "navy"
            ),
            stat(_("Open tasks"), tasks.count(), reverse("tasks:list"), "green"),
            stat(
                _("Attendance (30 days)"),
                f"{attendance_rate(history)}%",
                reverse("attendance:home"),
                "green",
            ),
        ],
        "panels": [
            panel(
                _("Assignments to do"),
                [
                    item(
                        a.title,
                        a.due_date.strftime("%d/%m %H:%M") if a.due_date else "",
                        a.get_absolute_url(),
                    )
                    for a in to_do[:6]
                ],
                _("You are up to date."),
                reverse("training:home"),
            ),
            panel(
                _("My tasks"),
                _task_items(tasks.order_by("confirmed_deadline")),
                _("No open task."),
                reverse("tasks:list"),
            ),
            panel(
                _("My recent reports"),
                [
                    item(
                        r.report_date.strftime("%d/%m"),
                        str(r.recipient),
                        r.get_absolute_url(),
                        r.get_status_display(),
                    )
                    for r in DailyReport.objects.filter(author=user).select_related(
                        "recipient"
                    )[:6]
                ],
                _("No report yet."),
                reverse("reports:create"),
            ),
            panel(
                _("My group"),
                [
                    item(
                        str(enrollment.group),
                        _("since %(d)s")
                        % {"d": enrollment.enrolled_on.strftime("%d/%m/%Y")},
                        enrollment.group.get_absolute_url(),
                    )
                ]
                if enrollment
                else [],
                _("You are not in a group yet."),
            ),
        ],
    }


def build_dashboard(user) -> dict:
    if user.is_superuser or user.role.code == RoleCode.COMPANY_MANAGER:
        context = _company(user)
    elif user.role.code == RoleCode.INTERN:
        context = _intern(user)
    else:
        context = _staff(user)
    context["today_attendance"] = user.attendances.filter(
        work_date=timezone.localdate()
    ).first()
    return context
