from django.urls import path

from . import views

app_name = "projects"

urlpatterns = [
    path("", views.project_list, name="list"),
    path("create/", views.project_create, name="create"),
    path("<uuid:project_id>/", views.project_detail, name="detail"),
    path("<uuid:project_id>/edit/", views.project_update, name="update"),
    path("<uuid:project_id>/status/", views.project_set_status, name="status"),
    path(
        "<uuid:project_id>/participants/", views.participant_add, name="participant_add"
    ),
    path(
        "<uuid:project_id>/participants/<uuid:participation_id>/remove/",
        views.participant_remove,
        name="participant_remove",
    ),
]
