from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include
from django.urls import path
from django.views import defaults as default_views
from django.views.generic import TemplateView
from drf_spectacular.views import SpectacularAPIView
from drf_spectacular.views import SpectacularSwaggerView
from rest_framework.authtoken.views import obtain_auth_token
from internship_management.users import views

urlpatterns = [
    path("", TemplateView.as_view(template_name="home/page/welcome.html"), name="home"),
    path(
        "about/",
        TemplateView.as_view(template_name="home/page/about.html"),
        name="about",
    ),
    path("i18n/", include("django.conf.urls.i18n")),

    # User-facing routes
    # Django Admin, use {% url 'admin:index' %}
    path(settings.ADMIN_URL, admin.site.urls),
    # User management
    path("users/", include("internship_management.users.urls", )),
    path("invitations/", include("internship_management.organization.urls")),
    path("departments/", include("internship_management.organization.department_urls")),
    path("projects/", include("internship_management.projects.urls")),
    path("tasks/", include("internship_management.tasks.urls")),
    path("reports/", include("internship_management.reports.urls")),
    path("training/", include("internship_management.training.urls")),
    path("attendance/", include("internship_management.attendance.urls")),
    path("notifications/", include("internship_management.notifications.urls")),
    path("discussions/", include("internship_management.discussions.urls")),
    #path("accounts/", include("allauth.urls")),
    # Your stuff: custom urls includes go here
    # ...
    # Media files
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]

# API URLS
urlpatterns += [
    # API base url
    path("api/", include("config.api_router")),
    # DRF auth token
    path("api/auth-token/", obtain_auth_token, name="obtain_auth_token"),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="api-schema"),
        name="api-docs",
    ),
]

if settings.DEBUG:
    # This allows the error pages to be debugged during development, just visit
    # these url in browser to see how these error pages look like.
    urlpatterns += [
        path(
            "400/",
            default_views.bad_request,
            kwargs={"exception": Exception("Bad Request!")},
        ),
        path(
            "403/",
            default_views.permission_denied,
            kwargs={"exception": Exception("Permission Denied")},
        ),
        path(
            "404/",
            default_views.page_not_found,
            kwargs={"exception": Exception("Page not Found")},
        ),
        path("500/", default_views.server_error),
    ]
    if "debug_toolbar" in settings.INSTALLED_APPS:
        import debug_toolbar

        urlpatterns = [
            path("__debug__/", include(debug_toolbar.urls)),
            *urlpatterns,
        ]
