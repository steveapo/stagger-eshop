"""URL routes of the accounts app: sign-up, login, logout, profile, password.

URL names are plain (no app_name), e.g. {% url 'home' %}, so every name must
be unique across the whole project.
"""

from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("accounts/register/", views.RegisterView.as_view(), name="register"),
    # Django's own login view. After a correct password it goes to ?next=
    # when that address is on this site, otherwise to LOGIN_REDIRECT_URL.
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="accounts/login.html"),
        name="login",
    ),
    # Django's own logout view. It accepts POST only (a GET gets 405), then
    # goes to LOGOUT_REDIRECT_URL.
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    # No user id in the address: the view always edits the logged-in person.
    path("accounts/profile/", views.ProfileView.as_view(), name="profile"),
    path("accounts/password/", views.PasswordChange.as_view(), name="password_change"),
    # Placeholder so that the redirect after login has somewhere to go.
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
]
