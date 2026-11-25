"""Views of the accounts app: registration, profile and a dashboard placeholder.

Login, logout and password change use Django's built-in views; they are
wired up in accounts/urls.py.
"""

from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.views.generic import CreateView, TemplateView

from .forms import RegistrationForm


class RegisterView(CreateView):
    """Show the sign-up form and create the account when it is valid."""

    form_class = RegistrationForm
    template_name = "accounts/register.html"

    def form_valid(self, form):
        """Save the new user, log them in and send them to their dashboard."""
        # save() hashes the password. The role is not a form field, so the
        # model default (Role.USER) is what gets stored.
        user = form.save()
        # Start the session now so the person does not have to log in again.
        login(self.request, user)
        return redirect("dashboard")


class DashboardView(LoginRequiredMixin, TemplateView):
    """Temporary landing page after login; the real dashboard replaces it later."""

    template_name = "accounts/dashboard.html"
