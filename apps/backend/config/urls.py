from django.conf import settings
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView

from modules.accounts.api.urls import auth_urlpatterns, users_urlpatterns
from modules.acquisition import api as acquisition_api
from modules.analytics import api as analytics_api
from modules.assessments import api as assessments_api
from modules.audit.api import AuditLogListView
from modules.communications import api as comms_api
from modules.communications.webhooks import WhatsAppWebhookView
from modules.consent import api as consent_api
from modules.crm import api as crm_api
from modules.crm import panel_api as crm_panel
from modules.documents import api as documents_api
from modules.legal_workflow import api as legal_api
from modules.organizations.api import CurrentOrganizationView, LawFirmView
from shared.infrastructure.health.views import liveness, readiness

api_v1: list[URLPattern | URLResolver] = [
    path("auth/", include(auth_urlpatterns)),
    path("users/", include(users_urlpatterns)),
    path("organizations/current/", CurrentOrganizationView.as_view(), name="organization-current"),
    path("organizations/law-firm/", LawFirmView.as_view(), name="organization-law-firm"),
    path("audit/", AuditLogListView.as_view(), name="audit"),
    path("consent-texts/", consent_api.ConsentTextListCreateView.as_view(), name="consent-texts"),
    path(
        "consent-texts/<uuid:pk>/approve/",
        consent_api.ConsentTextApproveView.as_view(),
        name="consent-text-approve",
    ),
    path("consents/", consent_api.ConsentListCreateView.as_view(), name="consents"),
    path(
        "consents/preferences/<str:token>/",
        consent_api.PreferencesView.as_view(),
        name="consent-preferences",
    ),
    path("consents/<uuid:pk>/", consent_api.ConsentDetailView.as_view(), name="consent-detail"),
    path(
        "consents/<uuid:pk>/revoke/", consent_api.ConsentRevokeView.as_view(), name="consent-revoke"
    ),
    path("leads/form/", crm_api.LeadFormView.as_view(), name="lead-form"),
    path("leads/", crm_api.LeadCreateView.as_view(), name="leads"),
    path("leads/outcome/", crm_api.LeadOutcomeView.as_view(), name="lead-outcome"),
    path("leads/captured/", crm_panel.CapturedListView.as_view(), name="lead-captured"),
    path("leads/captured.csv", crm_panel.CapturedCsvView.as_view(), name="lead-captured-csv"),
    path("leads/board/", crm_panel.LeadBoardView.as_view(), name="lead-board"),
    path("leads/team/", crm_panel.TeamView.as_view(), name="lead-team"),
    path("leads/<uuid:pk>/", crm_panel.LeadDetailView.as_view(), name="lead-detail"),
    path("leads/<uuid:pk>/stage/", crm_panel.LeadStageView.as_view(), name="lead-stage"),
    path("leads/<uuid:pk>/owner/", crm_panel.LeadOwnerView.as_view(), name="lead-owner"),
    path("leads/<uuid:pk>/notes/", crm_panel.LeadNotesView.as_view(), name="lead-notes"),
    path("assessments/", assessments_api.AssessmentListCreateView.as_view(), name="assessments"),
    path(
        "assessments/<uuid:pk>/",
        assessments_api.AssessmentDetailView.as_view(),
        name="assessment-detail",
    ),
    path("documents/", documents_api.DocumentListView.as_view(), name="documents"),
    path("documents/upload/", documents_api.StaffUploadView.as_view(), name="document-upload"),
    path(
        "documents/upload-links/",
        documents_api.UploadLinkView.as_view(),
        name="document-upload-link",
    ),
    path(
        "documents/link/<str:token>/",
        documents_api.PublicLinkView.as_view(),
        name="document-public-link",
    ),
    path(
        "documents/link/<str:token>/upload/",
        documents_api.PublicUploadView.as_view(),
        name="document-public-upload",
    ),
    path(
        "documents/link/<str:token>/<uuid:pk>/complete/",
        documents_api.PublicCompleteView.as_view(),
        name="document-public-complete",
    ),
    path("documents/<uuid:pk>/", documents_api.DocumentDetailView.as_view(), name="document"),
    path(
        "documents/<uuid:pk>/complete/",
        documents_api.StaffCompleteView.as_view(),
        name="document-complete",
    ),
    path(
        "documents/<uuid:pk>/download/",
        documents_api.DocumentDownloadView.as_view(),
        name="document-download",
    ),
    path("communications/", comms_api.CommunicationListCreateView.as_view(), name="communications"),
    path("notifications/", comms_api.NotificationListView.as_view(), name="notifications"),
    path(
        "notifications/read-all/",
        comms_api.NotificationReadAllView.as_view(),
        name="notifications-read-all",
    ),
    path("webhooks/whatsapp/", WhatsAppWebhookView.as_view(), name="webhook-whatsapp"),
    path("legal-cases/", legal_api.CaseListView.as_view(), name="legal-cases"),
    path("legal-cases/<uuid:pk>/", legal_api.CaseDetailView.as_view(), name="legal-case"),
    path("legal-cases/<uuid:pk>/start/", legal_api.CaseStartView.as_view(), name="legal-start"),
    path(
        "legal-cases/<uuid:pk>/request-documents/",
        legal_api.CaseRequestDocumentsView.as_view(),
        name="legal-request-documents",
    ),
    path(
        "legal-cases/<uuid:pk>/conclude/",
        legal_api.CaseConcludeView.as_view(),
        name="legal-conclude",
    ),
    path("legal-cases/<uuid:pk>/hired/", legal_api.CaseHiredView.as_view(), name="legal-hired"),
    path("analytics/visit/", analytics_api.VisitView.as_view(), name="analytics-visit"),
    path("analytics/overview/", analytics_api.OverviewView.as_view(), name="analytics-overview"),
    path(
        "analytics/acquisition/",
        analytics_api.AcquisitionView.as_view(),
        name="analytics-acquisition",
    ),
    path(
        "analytics/conversion/", analytics_api.ConversionView.as_view(), name="analytics-conversion"
    ),
    path(
        "campaigns/<uuid:pk>/spend/",
        acquisition_api.CampaignSpendView.as_view(),
        name="campaign-spend",
    ),
    path("campaigns/", acquisition_api.CampaignListCreateView.as_view(), name="campaigns"),
    path(
        "campaigns/<uuid:pk>/", acquisition_api.CampaignDetailView.as_view(), name="campaign-detail"
    ),
    path(
        "campaigns/<uuid:pk>/submit/",
        acquisition_api.CampaignSubmitView.as_view(),
        name="campaign-submit",
    ),
    path(
        "campaigns/<uuid:pk>/approve/",
        acquisition_api.CampaignApproveView.as_view(),
        name="campaign-approve",
    ),
    path(
        "campaigns/<uuid:pk>/archive/",
        acquisition_api.CampaignArchiveView.as_view(),
        name="campaign-archive",
    ),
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
