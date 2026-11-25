"""URL routes of the accounts app: sign-up, login, logout, profile, password.

URL names are plain (no app_name), e.g. {% url 'home' %}, so every name must
be unique across the whole project.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("accounts/register/", views.RegisterView.as_view(), name="register"),
    # Placeholder so that the redirect after login has somewhere to go.
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
]
