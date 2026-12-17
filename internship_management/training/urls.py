from django.urls import path

from . import views

app_name = "training"

urlpatterns = [
    path("", views.training_home, name="home"),
    path("specialities/new/", views.speciality_create, name="speciality_create"),
    path(
        "specialities/<uuid:speciality_id>/edit/",
        views.speciality_update,
        name="speciality_update",
    ),
    path("groups/new/", views.group_create, name="group_create"),
    path("groups/<uuid:group_id>/", views.group_detail, name="group_detail"),
    path("groups/<uuid:group_id>/edit/", views.group_update, name="group_update"),
    path("groups/<uuid:group_id>/enroll/", views.group_enroll, name="group_enroll"),
    path(
        "groups/<uuid:group_id>/supervisors/",
        views.group_add_supervisor,
        name="group_add_supervisor",
    ),
    path(
        "groups/<uuid:group_id>/programs/new/",
        views.program_create,
        name="program_create",
    ),
    path(
        "enrollments/<uuid:enrollment_id>/end/",
        views.enrollment_end,
        name="enrollment_end",
    ),
    path(
        "supervisions/<uuid:supervision_id>/end/",
        views.supervision_end,
        name="supervision_end",
    ),
    path("programs/<uuid:program_id>/", views.program_detail, name="program_detail"),
    path(
        "programs/<uuid:program_id>/edit/",
        views.program_update,
        name="program_update",
    ),
    path(
        "programs/<uuid:program_id>/status/",
        views.program_status,
        name="program_status",
    ),
    path(
        "programs/<uuid:program_id>/modules/new/",
        views.module_create,
        name="module_create",
    ),
    path("modules/<uuid:module_id>/edit/", views.module_update, name="module_update"),
    path(
        "modules/<uuid:module_id>/publish/",
        views.module_publish,
        name="module_publish",
    ),
    path(
        "modules/<uuid:module_id>/documents/new/",
        views.document_create,
        name="document_create",
    ),
    path(
        "modules/<uuid:module_id>/assignments/new/",
        views.assignment_create,
        name="assignment_create",
    ),
    path(
        "documents/<uuid:document_id>/edit/",
        views.document_update,
        name="document_update",
    ),
    path(
        "documents/<uuid:document_id>/publish/",
        views.document_publish,
        name="document_publish",
    ),
    path(
        "assignments/<uuid:assignment_id>/",
        views.assignment_detail,
        name="assignment_detail",
    ),
    path(
        "assignments/<uuid:assignment_id>/edit/",
        views.assignment_update,
        name="assignment_update",
    ),
    path(
        "assignments/<uuid:assignment_id>/status/",
        views.assignment_status,
        name="assignment_status",
    ),
    path(
        "assignments/<uuid:assignment_id>/submit/",
        views.assignment_submit,
        name="assignment_submit",
    ),
    path(
        "submissions/<uuid:submission_id>/review/",
        views.submission_review,
        name="submission_review",
    ),
    path("files/<str:kind>/<uuid:object_id>/", views.training_file, name="file"),
]
