from django.urls import path

from . import views

auth_urlpatterns = [
    path("csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("login/", views.LoginView.as_view(), name="auth-login"),
    path("mfa/setup/", views.MfaSetupView.as_view(), name="auth-mfa-setup"),
    path("mfa/verify/", views.MfaVerifyView.as_view(), name="auth-mfa-verify"),
    path("logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("refresh/", views.RefreshView.as_view(), name="auth-refresh"),
    path("me/", views.MeView.as_view(), name="auth-me"),
    path("organization/", views.SwitchOrganizationView.as_view(), name="auth-organization"),
    path("password/reset/", views.PasswordResetRequestView.as_view(), name="auth-reset"),
    path(
        "password/reset/confirm/",
        views.PasswordResetConfirmView.as_view(),
        name="auth-reset-confirm",
    ),
]

users_urlpatterns = [
    path("", views.MembersView.as_view(), name="users"),
    path("<uuid:membership_id>/", views.MemberDetailView.as_view(), name="user-detail"),
]
