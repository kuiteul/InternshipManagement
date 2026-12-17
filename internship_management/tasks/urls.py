from django.urls import path

from . import views

app_name = "tasks"

urlpatterns = [
    path("", views.task_list, name="list"),
    path("create/", views.task_create, name="create"),
    path("<uuid:task_id>/", views.task_detail, name="detail"),
    path("<uuid:task_id>/<slug:action>/", views.task_action, name="action"),
]
