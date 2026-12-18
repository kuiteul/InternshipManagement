from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages.middleware import MessageMiddleware
from django.contrib.sessions.middleware import SessionMiddleware
from django.http import HttpRequest
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from internship_management.users.forms import UserAdminChangeForm
from internship_management.users.tests.factories import UserFactory
from internship_management.users.views import UserRedirectView
from internship_management.users.views import UserUpdateView
from internship_management.users.views import user_detail_view

if TYPE_CHECKING:
    from django.test import RequestFactory

    from internship_management.users.models import User

pytestmark = pytest.mark.django_db


class TestUserUpdateView:
    """
    TODO:
        extracting view initialization code as class-scoped fixture
        would be great if only pytest-django supported non-function-scoped
        fixture db access -- this is a work-in-progress for now:
        https://github.com/pytest-dev/pytest-django/pull/258
    """

    def dummy_get_response(self, request: HttpRequest):
        return None

    def test_get_success_url(self, user: User, rf: RequestFactory):
        view = UserUpdateView()
        request = rf.get("/fake-url/")
        request.user = user

        view.request = request
        assert view.get_success_url() == f"/users/{user.pk}/"

    def test_get_object(self, user: User, rf: RequestFactory):
        view = UserUpdateView()
        request = rf.get("/fake-url/")
        request.user = user

        view.request = request

        assert view.get_object() == user

    def test_form_valid(self, user: User, rf: RequestFactory):
        view = UserUpdateView()
        request = rf.get("/fake-url/")

        # Add the session/message middleware to the request
        SessionMiddleware(self.dummy_get_response).process_request(request)
        MessageMiddleware(self.dummy_get_response).process_request(request)
        request.user = user

        view.request = request

        # Initialize the form
        form = UserAdminChangeForm()
        form.cleaned_data = {}
        form.instance = user
        view.form_valid(form)

        messages_sent = [m.message for m in messages.get_messages(request)]
        assert messages_sent == [_("Information successfully updated")]


class TestUserRedirectView:
    def test_get_redirect_url(self, user: User, rf: RequestFactory):
        view = UserRedirectView()
        request = rf.get("/fake-url")
        request.user = user

        view.request = request
        assert view.get_redirect_url() == f"/users/{user.pk}/"


class TestUserDetailView:
    def test_authenticated(self, user: User, rf: RequestFactory):
        request = rf.get("/fake-url/")
        request.user = UserFactory.create()
        response = user_detail_view(request, pk=user.pk)

        assert response.status_code == HTTPStatus.OK

    def test_not_authenticated(self, user: User, rf: RequestFactory):
        request = rf.get("/fake-url/")
        request.user = AnonymousUser()
        response = user_detail_view(request, pk=user.pk)
        login_url = reverse(settings.LOGIN_URL)

        assert isinstance(response, HttpResponseRedirect)
        assert response.status_code == HTTPStatus.FOUND
        assert response.url == f"{login_url}?next=/fake-url/"


@pytest.mark.parametrize(
    "role_code",
    ["COMPANY_MANAGER", "DEPARTMENT_MANAGER", "EMPLOYEE", "INTERN"],
)
def test_dashboard_renders_for_every_role(client, role_code):
    from internship_management.users.models import Role  # noqa: PLC0415
    from internship_management.users.tests.factories import UserFactory  # noqa: PLC0415

    user = UserFactory.create(role=Role.get(role_code))
    client.force_login(user)
    response = client.get(reverse("users:dashboard"))
    assert response.status_code == 200  # noqa: PLR2004
    assert len(response.context["stats"]) == 4  # noqa: PLR2004


def test_dashboard_is_translated_into_french(client):
    from internship_management.users.models import Role  # noqa: PLC0415
    from internship_management.users.tests.factories import UserFactory  # noqa: PLC0415

    user = UserFactory.create(role=Role.get("DEPARTMENT_MANAGER"))
    client.force_login(user)
    client.cookies["django_language"] = "fr-fr"
    html = client.get(reverse("users:dashboard")).content.decode()
    assert "Mes tâches ouvertes" in html
    assert "Chef de département" in html
