from django.conf import settings
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView

from modules.accounts.api.urls import auth_urlpatterns, users_urlpatterns
from modules.audit.api import AuditLogListView
from modules.organizations.api import CurrentOrganizationView
from shared.infrastructure.health.views import liveness, readiness

api_v1: list[URLPattern | URLResolver] = [
    path("auth/", include(auth_urlpatterns)),
    path("users/", include(users_urlpatterns)),
    path("organizations/current/", CurrentOrganizationView.as_view(), name="organization-current"),
    path("audit/", AuditLogListView.as_view(), name="audit"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

urlpatterns = [
    path("health/live/", liveness, name="health-live"),
    path("health/ready/", readiness, name="health-ready"),
    path("api/v1/", include(api_v1)),
]

if settings.DEBUG:
    urlpatterns.append(path("django-admin/", admin.site.urls))
