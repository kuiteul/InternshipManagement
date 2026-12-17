from django.urls import path

from . import department_views as views

app_name = "departments"

urlpatterns = [
    path("", views.department_list, name="list"),
    path("create/", views.department_create, name="create"),
    path("<uuid:department_id>/", views.department_detail, name="detail"),
    path("<uuid:department_id>/edit/", views.department_update, name="update"),
    path("<uuid:department_id>/toggle/", views.department_toggle_active, name="toggle"),
    path(
        "<uuid:department_id>/manager/",
        views.department_appoint_manager,
        name="appoint",
    ),
    path("<uuid:department_id>/join/", views.membership_request, name="join"),
    path(
        "memberships/<uuid:membership_id>/approve/",
        views.membership_approve,
        name="approve",
    ),
    path(
        "memberships/<uuid:membership_id>/reject/",
        views.membership_reject,
        name="reject",
    ),
    path(
        "memberships/<uuid:membership_id>/primary/",
        views.membership_make_primary,
        name="primary",
    ),
    path("memberships/<uuid:membership_id>/end/", views.membership_end, name="end"),
]
