from django.urls import path

from . import views

app_name = "discussions"

urlpatterns = [
    path(
        "attachments/<uuid:attachment_id>/",
        views.download_attachment,
        name="attachment",
    ),
    path("<str:kind>/<uuid:space_id>/", views.post_message, name="post"),
]
