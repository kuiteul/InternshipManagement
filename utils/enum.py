from django.db import models
from django.utils.translation import gettext_lazy as _


class RoleCode(models.TextChoices):
    """The four standard roles of OWMP (FR-005). One role per user."""

    COMPANY_MANAGER = "COMPANY_MANAGER", _("Company manager")
    DEPARTMENT_MANAGER = "DEPARTMENT_MANAGER", _("Department manager")
    EMPLOYEE = "EMPLOYEE", _("Employee")
    INTERN = "INTERN", _("Intern")


class PermissionModule(models.TextChoices):
    ACCOUNTS = "accounts", _("Accounts")
    DEPARTMENTS = "departments", _("Departments")
    PROJECTS = "projects", _("Projects")
    TASKS = "tasks", _("Tasks")
    REPORTS = "reports", _("Reports")
    TRAINING = "training", _("Training")


class InvitationStatus(models.TextChoices):
    PENDING = "PENDING", _("Pending")
    ACCEPTED = "ACCEPTED", _("Accepted")
    EXPIRED = "EXPIRED", _("Expired")
    CANCELLED = "CANCELLED", _("Cancelled")


class TrainingProgramStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    ACTIVE = "ACTIVE", _("Active")
    COMPLETED = "COMPLETED", _("Completed")


class ModuleStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    PUBLISHED = "PUBLISHED", _("Published")


class DocumentStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    PUBLISHED = "PUBLISHED", _("Published")


class AssignmentStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    PUBLISHED = "PUBLISHED", _("Published")
    CLOSED = "CLOSED", _("Closed")


class SubmissionStatus(models.TextChoices):
    TO_DO = "TO_DO", _("To do")
    SUBMITTED = "SUBMITTED", _("Submitted")
    VALIDATED = "VALIDATED", _("Validated")
    REJECTED = "REJECTED", _("Rejected")


class EnrollmentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", _("Active")
    COMPLETED = "COMPLETED", _("Completed")
    WITHDRAWN = "WITHDRAWN", _("Withdrawn")


class AttendanceStatus(models.TextChoices):
    PRESENT = "PRESENT", _("Present")
    LATE = "LATE", _("Late")
    ABSENT = "ABSENT", _("Absent")


class AttendanceMethod(models.TextChoices):
    MANUAL = "MANUAL", _("Recorded by a manager")
    SELF_CHECK_IN = "SELF_CHECK_IN", _("Self check-in")


class FeedbackSticker(models.TextChoices):
    GOOD = "GOOD", _("Good")
    VERY_GOOD = "VERY_GOOD", _("Very good")
    NEEDS_IMPROVEMENT = "NEEDS_IMPROVEMENT", _("Needs improvement")
    EXCELLENT = "EXCELLENT", _("Excellent")


class NotificationType(models.TextChoices):
    TASK_ASSIGNED = "TASK_ASSIGNED", _("Task assigned")
    DEADLINE_PROPOSED = "DEADLINE_PROPOSED", _("Deadline proposed")
    DEADLINE_CONFIRMED = "DEADLINE_CONFIRMED", _("Deadline confirmed")
    WORK_SUBMITTED = "WORK_SUBMITTED", _("Work submitted")
    WORK_REVIEWED = "WORK_REVIEWED", _("Work reviewed")
    MENTIONED = "MENTIONED", _("Mentioned")
    REPORT_RECEIVED = "REPORT_RECEIVED", _("Report received")
    REPORT_FEEDBACK = "REPORT_FEEDBACK", _("Report feedback")
    INVITATION_ACCEPTED = "INVITATION_ACCEPTED", _("Invitation accepted")


class MembershipStatus(models.TextChoices):
    PENDING = "PENDING", _("Pending")
    APPROVED = "APPROVED", _("Approved")
    REJECTED = "REJECTED", _("Rejected")
    ENDED = "ENDED", _("Ended")


class Priority(models.TextChoices):
    LOW = "LOW", _("Low")
    MEDIUM = "MEDIUM", _("Medium")
    HIGH = "HIGH", _("High")
    CRITICAL = "CRITICAL", _("Critical")


class ProjectStatus(models.TextChoices):
    PLANNED = "PLANNED", _("Planned")
    ACTIVE = "ACTIVE", _("Active")
    ON_HOLD = "ON_HOLD", _("On hold")
    COMPLETED = "COMPLETED", _("Completed")
    ARCHIVED = "ARCHIVED", _("Archived")


class ProjectRole(models.TextChoices):
    MEMBER = "MEMBER", _("Member")
    LEAD = "LEAD", _("Lead")
    OBSERVER = "OBSERVER", _("Observer")


class TaskStatus(models.TextChoices):
    TODO = "TODO", _("To do")
    IN_PROGRESS = "IN_PROGRESS", _("In progress")
    SUBMITTED = "SUBMITTED", _("Submitted")
    VALIDATED = "VALIDATED", _("Validated")
    REJECTED = "REJECTED", _("Rejected")
    CANCELLED = "CANCELLED", _("Cancelled")


class AssignmentEndReason(models.TextChoices):
    REASSIGNED = "REASSIGNED", _("Reassigned")
    COMPLETED = "COMPLETED", _("Completed")
    CANCELLED = "CANCELLED", _("Cancelled")


class DeadlineDecision(models.TextChoices):
    PENDING = "PENDING", _("Pending")
    ACCEPTED = "ACCEPTED", _("Accepted")
    MODIFIED = "MODIFIED", _("Modified")
    NEW_PROPOSAL_REQUESTED = "NEW_PROPOSAL_REQUESTED", _("New proposal requested")


class ReviewDecision(models.TextChoices):
    PENDING = "PENDING", _("Pending")
    VALIDATED = "VALIDATED", _("Validated")
    REJECTED = "REJECTED", _("Rejected")


class ReopenDecision(models.TextChoices):
    PENDING = "PENDING", _("Pending")
    APPROVED = "APPROVED", _("Approved")
    REFUSED = "REFUSED", _("Refused")


class TaskEventType(models.TextChoices):
    CREATED = "CREATED", _("Created")
    ASSIGNED = "ASSIGNED", _("Assigned")
    REASSIGNED = "REASSIGNED", _("Reassigned")
    DEADLINE_PROPOSED = "DEADLINE_PROPOSED", _("Deadline proposed")
    DEADLINE_CONFIRMED = "DEADLINE_CONFIRMED", _("Deadline confirmed")
    DEADLINE_CHANGED = "DEADLINE_CHANGED", _("Deadline changed")
    PROGRESS_UPDATED = "PROGRESS_UPDATED", _("Progress updated")
    SUBMITTED = "SUBMITTED", _("Submitted")
    VALIDATED = "VALIDATED", _("Validated")
    REJECTED = "REJECTED", _("Rejected")
    REOPEN_REQUESTED = "REOPEN_REQUESTED", _("Reopen requested")
    REOPENED = "REOPENED", _("Reopened")
    CANCELLED = "CANCELLED", _("Cancelled")


class ReportStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    SUBMITTED = "SUBMITTED", _("Submitted")
    ACKNOWLEDGED = "ACKNOWLEDGED", _("Acknowledged")
    CLARIFICATION_REQUESTED = "CLARIFICATION_REQUESTED", _("Clarification requested")


class FeedbackKind(models.TextChoices):
    COMMENT = "COMMENT", _("Comment")
    CLARIFICATION_REQUEST = "CLARIFICATION_REQUEST", _("Clarification request")
