from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import FileResponse
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from utils.enum import AssignmentStatus
from utils.enum import DocumentStatus
from utils.enum import EnrollmentStatus
from utils.enum import ModuleStatus
from utils.enum import SubmissionStatus
from utils.enum import TrainingProgramStatus

from .access import can_design
from .access import can_manage_department
from .access import can_manage_group
from .access import can_view_group
from .access import managed_departments
from .access import visible_specialities
from .forms import AssignmentForm
from .forms import DocumentForm
from .forms import EndEnrollmentForm
from .forms import EnrollForm
from .forms import GroupForm
from .forms import ModuleForm
from .forms import ProgramForm
from .forms import ReviewForm
from .forms import SpecialityForm
from .forms import SubmissionForm
from .forms import SupervisorForm
from .models import Assignment
from .models import AssignmentSubmission
from .models import Document
from .models import Enrollment
from .models import Group
from .models import Module
from .models import Speciality
from .models import Supervision
from .models import TrainingProgram


def _form_page(request, form, *, title, back_url, kicker=_("Training"), help_text=None):
    return render(
        request,
        "components/form_page.html",
        {
            "form": form,
            "page_title": title,
            "page_kicker": kicker,
            "page_help": help_text,
            "back_url": back_url,
        },
    )


def _stamp(obj, user):
    if not obj.pk:
        obj.created_by = user
    obj.updated_by = user
    return obj


def _run(request, action):
    """Run a model action and turn a ValidationError into a flash message."""
    try:
        with transaction.atomic():
            action()
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return False
    return True


# --- Home -------------------------------------------------------------------


@login_required
def training_home(request):
    user = request.user
    enrollment = (
        Enrollment.objects.filter(intern=user, status=EnrollmentStatus.ACTIVE)
        .select_related("group__speciality")
        .first()
    )
    if enrollment and not managed_departments(user).exists():
        return redirect(enrollment.group)
    specialities = visible_specialities(user).prefetch_related("groups")
    supervised = Group.objects.filter(
        supervisions__supervisor=user,
        supervisions__is_active=True,
    ).select_related("speciality")
    return render(
        request,
        "training/home.html",
        {
            "specialities": specialities,
            "supervised_groups": supervised,
            "can_create": managed_departments(user).exists(),
            "enrollment": enrollment,
        },
    )


# --- Specialities and groups -------------------------------------------------


@login_required
def speciality_create(request):
    departments = managed_departments(request.user)
    if not departments.exists():
        raise PermissionDenied
    form = SpecialityForm(request.POST or None, departments=departments)
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        form.save()
        messages.success(request, _("Speciality created."))
        return redirect("training:home")
    return _form_page(
        request,
        form,
        title=_("New speciality"),
        back_url=reverse("training:home"),
    )


@login_required
def speciality_update(request, speciality_id):
    speciality = get_object_or_404(Speciality, pk=speciality_id)
    if not can_manage_department(request.user, speciality.department):
        raise PermissionDenied
    form = SpecialityForm(
        request.POST or None,
        instance=speciality,
        departments=managed_departments(request.user),
    )
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        form.save()
        messages.success(request, _("Speciality updated."))
        return redirect("training:home")
    return _form_page(
        request,
        form,
        title=_("Edit speciality"),
        back_url=reverse("training:home"),
    )


@login_required
def group_create(request):
    specialities = Speciality.objects.filter(
        is_active=True,
        department__in=managed_departments(request.user),
    )
    if not specialities.exists():
        raise PermissionDenied
    initial = (
        {"speciality": request.GET.get("speciality")}
        if request.GET.get("speciality")
        else None
    )
    form = GroupForm(request.POST or None, initial=initial, specialities=specialities)
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        group = form.save()
        messages.success(request, _("Group created."))
        return redirect(group)
    return _form_page(
        request,
        form,
        title=_("New group"),
        back_url=reverse("training:home"),
    )


@login_required
def group_update(request, group_id):
    group = get_object_or_404(
        Group.objects.select_related("speciality__department"),
        pk=group_id,
    )
    if not can_manage_group(request.user, group):
        raise PermissionDenied
    specialities = Speciality.objects.filter(
        department__in=managed_departments(request.user),
    )
    form = GroupForm(request.POST or None, instance=group, specialities=specialities)
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        form.save()
        messages.success(request, _("Group updated."))
        return redirect(group)
    return _form_page(
        request,
        form,
        title=_("Edit group"),
        back_url=group.get_absolute_url(),
    )


@login_required
def group_detail(request, group_id):
    group = get_object_or_404(
        Group.objects.select_related("speciality__department"),
        pk=group_id,
    )
    user = request.user
    if not can_view_group(user, group):
        raise PermissionDenied
    manage = can_manage_group(user, group)
    design = can_design(user, group)
    programs = group.programs.select_related("designer")
    if not design:
        programs = programs.exclude(status=TrainingProgramStatus.DRAFT)
    context = {
        "group": group,
        "programs": programs,
        "can_manage": manage,
        "can_design": design,
        "enrollments": group.active_enrollments() if design else None,
        "past_enrollments": group.enrollments.exclude(
            status=EnrollmentStatus.ACTIVE,
        ).select_related("intern")
        if design
        else None,
        "supervisions": group.active_supervisions(),
    }
    if manage:
        context["enroll_form"] = EnrollForm()
        context["end_form"] = EndEnrollmentForm()
        context["supervisor_form"] = SupervisorForm(group=group)
    return render(request, "training/group_detail.html", context)


@require_POST
@login_required
def group_enroll(request, group_id):
    group = get_object_or_404(Group, pk=group_id)
    if not can_manage_group(request.user, group):
        raise PermissionDenied
    form = EnrollForm(request.POST)
    if form.is_valid():
        if _run(
            request,
            lambda: group.enroll(form.cleaned_data["intern"], by=request.user),
        ):
            messages.success(request, _("Intern enrolled."))
    else:
        messages.error(request, _("Choose an intern without an active group."))
    return redirect(group)


@require_POST
@login_required
def enrollment_end(request, enrollment_id):
    enrollment = get_object_or_404(
        Enrollment.objects.select_related("group"),
        pk=enrollment_id,
    )
    if not can_manage_group(request.user, enrollment.group):
        raise PermissionDenied
    form = EndEnrollmentForm(request.POST)
    if form.is_valid() and _run(
        request,
        lambda: enrollment.end(form.cleaned_data["status"], by=request.user),
    ):
        messages.success(request, _("Enrollment ended."))
    return redirect(enrollment.group)


@require_POST
@login_required
def group_add_supervisor(request, group_id):
    group = get_object_or_404(Group, pk=group_id)
    if not can_manage_group(request.user, group):
        raise PermissionDenied
    form = SupervisorForm(request.POST, group=group)
    if form.is_valid():
        if _run(
            request,
            lambda: group.add_supervisor(
                form.cleaned_data["supervisor"],
                by=request.user,
            ),
        ):
            messages.success(request, _("Supervisor added."))
    else:
        messages.error(request, _("Choose a supervisor."))
    return redirect(group)


@require_POST
@login_required
def supervision_end(request, supervision_id):
    supervision = get_object_or_404(
        Supervision.objects.select_related("group"),
        pk=supervision_id,
    )
    if not can_manage_group(request.user, supervision.group):
        raise PermissionDenied
    supervision.end(by=request.user)
    messages.success(request, _("Supervision ended."))
    return redirect(supervision.group)


# --- Programs and modules -----------------------------------------------------


def _get_program(request, program_id, *, design=False):
    program = get_object_or_404(
        TrainingProgram.objects.select_related(
            "group__speciality__department",
            "designer",
        ),
        pk=program_id,
    )
    if can_design(request.user, program.group):
        return program
    if (
        design
        or not program.is_visible_to_interns
        or not can_view_group(request.user, program.group)
    ):
        raise PermissionDenied
    return program


@login_required
def program_create(request, group_id):
    group = get_object_or_404(
        Group.objects.select_related("speciality__department"),
        pk=group_id,
    )
    if not can_design(request.user, group):
        raise PermissionDenied
    form = ProgramForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        program = _stamp(form.instance, request.user)
        program.group = group
        program.designer = request.user
        program.save()
        messages.success(request, _("Training program created."))
        return redirect(program)
    return _form_page(
        request,
        form,
        title=_("New training program"),
        back_url=group.get_absolute_url(),
    )


@login_required
def program_update(request, program_id):
    program = _get_program(request, program_id, design=True)
    form = ProgramForm(request.POST or None, instance=program)
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        form.save()
        messages.success(request, _("Training program updated."))
        return redirect(program)
    return _form_page(
        request,
        form,
        title=_("Edit training program"),
        back_url=program.get_absolute_url(),
    )


@login_required
def program_detail(request, program_id):
    program = _get_program(request, program_id)
    design = can_design(request.user, program.group)
    modules = program.modules.prefetch_related("documents", "assignments")
    if not design:
        modules = modules.filter(status=ModuleStatus.PUBLISHED)
    sections = []
    for module in modules:
        documents = list(module.documents.all())
        assignments = list(module.assignments.all())
        if not design:
            documents = [d for d in documents if d.status == DocumentStatus.PUBLISHED]
            assignments = [a for a in assignments if a.status != AssignmentStatus.DRAFT]
        sections.append(
            {"module": module, "documents": documents, "assignments": assignments},
        )
    submissions = {}
    if not design:
        submissions = {
            s.assignment_id: s
            for s in AssignmentSubmission.objects.filter(
                intern=request.user,
                assignment__module__program=program,
            )
        }
    for section in sections:
        for assignment in section["assignments"]:
            assignment.my_submission = submissions.get(assignment.pk)
    return render(
        request,
        "training/program_detail.html",
        {"program": program, "sections": sections, "can_design": design},
    )


@require_POST
@login_required
def program_status(request, program_id):
    program = _get_program(request, program_id, design=True)
    status = request.POST.get("status")
    if _run(request, lambda: program.set_status(status, by=request.user)):
        messages.success(request, _("Program status updated."))
    return redirect(program)


@login_required
def module_create(request, program_id):
    program = _get_program(request, program_id, design=True)
    form = ModuleForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        module = _stamp(form.instance, request.user)
        module.program = program
        module.position = program.next_position()
        module.save()
        messages.success(request, _("Module added."))
        return redirect(module.get_absolute_url())
    return _form_page(
        request,
        form,
        title=_("New module"),
        back_url=program.get_absolute_url(),
    )


def _get_module(request, module_id):
    module = get_object_or_404(
        Module.objects.select_related("program__group__speciality__department"),
        pk=module_id,
    )
    if not can_design(request.user, module.program.group):
        raise PermissionDenied
    return module


@login_required
def module_update(request, module_id):
    module = _get_module(request, module_id)
    form = ModuleForm(request.POST or None, instance=module)
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        form.save()
        messages.success(request, _("Module updated."))
        return redirect(module.get_absolute_url())
    return _form_page(
        request,
        form,
        title=_("Edit module"),
        back_url=module.get_absolute_url(),
    )


@require_POST
@login_required
def module_publish(request, module_id):
    module = _get_module(request, module_id)
    module.publish(by=request.user)
    messages.success(request, _("Module published."))
    return redirect(module.get_absolute_url())


# --- Documents and assignments ------------------------------------------------


@login_required
def document_create(request, module_id):
    module = _get_module(request, module_id)
    form = DocumentForm(request.POST or None, request.FILES or None)
    form.instance.module = module
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        form.save()
        messages.success(request, _("Document added."))
        return redirect(module.get_absolute_url())
    return _form_page(
        request,
        form,
        title=_("New document"),
        back_url=module.get_absolute_url(),
    )


def _get_document(request, document_id, *, design=False):
    document = get_object_or_404(
        Document.objects.select_related("module__program__group"),
        pk=document_id,
    )
    group = document.module.program.group
    if can_design(request.user, group):
        return document
    visible = (
        document.status == DocumentStatus.PUBLISHED
        and document.module.status == ModuleStatus.PUBLISHED
        and document.module.program.is_visible_to_interns
    )
    if design or not visible or not can_view_group(request.user, group):
        raise PermissionDenied
    return document


@login_required
def document_update(request, document_id):
    document = _get_document(request, document_id, design=True)
    form = DocumentForm(request.POST or None, request.FILES or None, instance=document)
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        form.save()
        messages.success(request, _("Document updated."))
        return redirect(document.module.get_absolute_url())
    return _form_page(
        request,
        form,
        title=_("Edit document"),
        back_url=document.module.get_absolute_url(),
    )


@require_POST
@login_required
def document_publish(request, document_id):
    document = _get_document(request, document_id, design=True)
    document.publish(by=request.user)
    messages.success(request, _("Document published."))
    return redirect(document.module.get_absolute_url())


@login_required
def assignment_create(request, module_id):
    module = _get_module(request, module_id)
    form = AssignmentForm(request.POST or None, request.FILES or None)
    form.instance.module = module
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        assignment = form.save()
        messages.success(request, _("Assignment added."))
        return redirect(assignment)
    return _form_page(
        request,
        form,
        title=_("New assignment"),
        back_url=module.get_absolute_url(),
    )


def _get_assignment(request, assignment_id, *, design=False):
    assignment = get_object_or_404(
        Assignment.objects.select_related(
            "module__program__group__speciality__department",
        ),
        pk=assignment_id,
    )
    group = assignment.module.program.group
    if can_design(request.user, group):
        return assignment
    visible = (
        assignment.status != AssignmentStatus.DRAFT
        and assignment.module.status == ModuleStatus.PUBLISHED
        and assignment.module.program.is_visible_to_interns
    )
    if design or not visible or not can_view_group(request.user, group):
        raise PermissionDenied
    return assignment


@login_required
def assignment_update(request, assignment_id):
    assignment = _get_assignment(request, assignment_id, design=True)
    form = AssignmentForm(
        request.POST or None,
        request.FILES or None,
        instance=assignment,
    )
    if request.method == "POST" and form.is_valid():
        _stamp(form.instance, request.user)
        form.save()
        messages.success(request, _("Assignment updated."))
        return redirect(assignment)
    return _form_page(
        request,
        form,
        title=_("Edit assignment"),
        back_url=assignment.get_absolute_url(),
    )


@login_required
def assignment_detail(request, assignment_id):
    assignment = _get_assignment(request, assignment_id)
    design = can_design(request.user, assignment.module.program.group)
    context = {"assignment": assignment, "can_design": design}
    if design:
        submitted = {
            s.intern_id: s
            for s in assignment.submissions.select_related("intern", "reviewed_by")
        }
        rows = [
            {"intern": e.intern, "submission": submitted.pop(e.intern_id, None)}
            for e in assignment.module.program.group.active_enrollments()
        ]
        rows += [{"intern": s.intern, "submission": s} for s in submitted.values()]
        context["rows"] = rows
        context["review_form"] = ReviewForm()
    else:
        submission = assignment.submissions.filter(intern=request.user).first()
        context["submission"] = submission
        can_submit = assignment.is_open and (
            submission is None
            or submission.status in (SubmissionStatus.TO_DO, SubmissionStatus.REJECTED)
        )
        context["submit_form"] = SubmissionForm() if can_submit else None
    return render(request, "training/assignment_detail.html", context)


@require_POST
@login_required
def assignment_status(request, assignment_id):
    assignment = _get_assignment(request, assignment_id, design=True)
    status = request.POST.get("status")
    if _run(request, lambda: assignment.set_status(status, by=request.user)):
        messages.success(request, _("Assignment status updated."))
    return redirect(assignment)


@require_POST
@login_required
def assignment_submit(request, assignment_id):
    assignment = _get_assignment(request, assignment_id)
    group = assignment.module.program.group
    if can_design(request.user, group) or not can_view_group(request.user, group):
        raise PermissionDenied
    form = SubmissionForm(request.POST, request.FILES)
    if not form.is_valid():
        for errors in form.errors.values():
            messages.error(request, " ".join(errors))
        return redirect(assignment)
    if _run(
        request,
        lambda: assignment.submit(
            request.user,
            file=form.cleaned_data.get("file"),
            link=form.cleaned_data.get("link") or "",
            comment=form.cleaned_data.get("comment") or "",
        ),
    ):
        messages.success(request, _("Work handed in."))
    return redirect(assignment)


@require_POST
@login_required
def submission_review(request, submission_id):
    submission = get_object_or_404(
        AssignmentSubmission.objects.select_related(
            "assignment__module__program__group",
        ),
        pk=submission_id,
    )
    if not can_design(request.user, submission.assignment.module.program.group):
        raise PermissionDenied
    form = ReviewForm(request.POST)
    if form.is_valid() and _run(
        request,
        lambda: submission.review(
            request.user,
            validated=form.cleaned_data["decision"] == "validate",
            comment=form.cleaned_data["comment"],
            sticker=form.cleaned_data["sticker"] or None,
        ),
    ):
        messages.success(request, _("Review saved."))
    return redirect(submission.assignment)


# --- Files --------------------------------------------------------------------


@login_required
def training_file(request, kind, object_id):
    if kind == "document":
        obj = _get_document(request, object_id)
    elif kind == "assignment":
        obj = _get_assignment(request, object_id)
    elif kind == "submission":
        obj = get_object_or_404(
            AssignmentSubmission.objects.select_related(
                "assignment__module__program__group",
            ),
            pk=object_id,
        )
        if obj.intern_id != request.user.pk and not can_design(
            request.user,
            obj.assignment.module.program.group,
        ):
            raise PermissionDenied
    else:
        raise Http404
    if not obj.file:
        raise Http404
    return FileResponse(
        obj.file.open("rb"),
        as_attachment=True,
        filename=obj.file.name.rsplit("/", 1)[-1],
    )
