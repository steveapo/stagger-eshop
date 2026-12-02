"""Views of the accounts app: registration and profile.

Login, logout and password change use Django's built-in views; they are
wired up in accounts/urls.py.
"""

from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView, UpdateView

from .forms import ProfileForm, RegistrationForm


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


class ProfileView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    """Let the logged-in person view and edit their own details.

    LoginRequiredMixin comes first so that an anonymous visitor is sent to
    the login page before anything else runs.
    """

    form_class = ProfileForm
    template_name = "accounts/profile.html"
    success_url = reverse_lazy("profile")
    success_message = "Your profile was saved."

    def get_object(self, queryset=None):
        """Always edit the person who is logged in.

        There is no user id in the URL or the form, so there is no way to
        ask this view for somebody else's account.
        """
        return self.request.user


class SettingsView(LoginRequiredMixin, TemplateView):
    """The settings page: the sound switch and links to the account pages.

    Nothing is saved on the server here. The sound choice lives in the
    browser (localStorage, see static/js/clack.js), and the profile and
    password have their own pages with their own forms.
    """

    template_name = "accounts/settings.html"


class PasswordChange(SuccessMessageMixin, PasswordChangeView):
    """Django's password change view, configured for this site.

    The built-in view does the work: it requires a login, asks for the
    current password, runs the strength rules on the new one and keeps the
    person logged in afterwards. We only choose the template, where to go
    next and the notice shown there.
    """

    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("profile")
    success_message = "Your password was changed."
