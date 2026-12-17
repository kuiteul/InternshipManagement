from django.urls import path

from . import views

app_name = "attendance"

urlpatterns = [
    path("", views.attendance_home, name="home"),
    path("check-in/", views.check_in, name="check_in"),
    path("check-out/", views.check_out, name="check_out"),
    path("sheet/", views.attendance_sheet, name="sheet"),
    path("sheet/<uuid:user_id>/", views.attendance_record, name="record"),
]
