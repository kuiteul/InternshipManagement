from datetime import date
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from internship_management.users.models import User

from .access import recordable_users
from .forms import RecordForm
from .models import Attendance
from .models import attendance_rate
from .models import workday_start


def _parse_date(value):
    try:
        return date.fromisoformat(value)
    except TypeError, ValueError:
        return timezone.localdate()


@login_required
def attendance_home(request):
    user = request.user
    since = timezone.localdate() - timedelta(days=30)
    history = user.attendances.filter(work_date__gte=since)
    return render(
        request,
        "attendance/home.html",
        {
            "today": user.attendances.filter(work_date=timezone.localdate()).first(),
            "history": history,
            "rate": attendance_rate(history),
            "workday_start": workday_start(),
            "can_record": recordable_users(user).exists(),
        },
    )


@require_POST
@login_required
def check_in(request):
    try:
        record = Attendance.check_in_now(request.user)
        messages.success(
            request,
            _("Checked in at %(t)s.") % {"t": record.check_in.strftime("%H:%M")},
        )
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    return redirect("attendance:home")


@require_POST
@login_required
def check_out(request):
    record = request.user.attendances.filter(work_date=timezone.localdate()).first()
    try:
        if record is None:
            raise ValidationError(_("Check in first; you can check out once."))
        record.check_out_now(request.user)
        messages.success(request, _("Checked out. Have a good evening!"))
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    return redirect("attendance:home")


@login_required
def attendance_sheet(request):
    people = recordable_users(request.user)
    if not people.exists():
        raise PermissionDenied
    day = _parse_date(request.GET.get("date"))
    records = {
        r.user_id: r for r in Attendance.objects.filter(work_date=day, user__in=people)
    }
    rows = []
    for person in people:
        record = records.get(person.pk)
        initial = (
            {
                "status": record.status,
                "check_in": record.check_in,
                "check_out": record.check_out,
            }
            if record
            else {"status": "PRESENT", "check_in": workday_start()}
        )
        rows.append(
            {
                "person": person,
                "record": record,
                "form": RecordForm(initial=initial, prefix=str(person.pk)),
            }
        )
    return render(
        request,
        "attendance/sheet.html",
        {
            "day": day,
            "previous": day - timedelta(days=1),
            "next": day + timedelta(days=1),
            "rows": rows,
            "present": sum(1 for r in records.values() if r.status != "ABSENT"),
        },
    )


@require_POST
@login_required
def attendance_record(request, user_id):
    person = get_object_or_404(User, pk=user_id)
    if not recordable_users(request.user).filter(pk=person.pk).exists():
        raise PermissionDenied
    day = _parse_date(request.POST.get("date"))
    if day > timezone.localdate():
        messages.error(request, _("Attendance cannot be recorded in advance."))
    else:
        form = RecordForm(request.POST, prefix=str(person.pk))
        if form.is_valid():
            Attendance.record(
                person,
                request.user,
                day,
                form.cleaned_data["status"],
                form.cleaned_data["check_in"],
                form.cleaned_data["check_out"],
            )
            messages.success(
                request, _("Attendance saved for %(name)s.") % {"name": person}
            )
        else:
            messages.error(
                request, " ".join(e for errors in form.errors.values() for e in errors)
            )
    return redirect(
        f"{reverse('attendance:sheet')}?date={day.isoformat()}#person-{person.pk}"
    )
