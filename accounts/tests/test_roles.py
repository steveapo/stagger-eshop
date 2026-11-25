"""Tests for the role mixins that protect staff and administrator pages.

The mixins are tested on two throwaway views, so a change to a real page
cannot hide a fault in the mixin itself. This module is its own URL table:
the two throwaway routes first, then every route of the project. The project
routes are needed because base.html (and so the login and 403 pages) links
to other pages with {% url %}; a name missing from the table would make
those pages fail to render.
"""

from django.http import HttpResponse
from django.test import TestCase, override_settings
from django.urls import path, reverse
from django.views import View

from accounts.mixins import AdministratorRequiredMixin, StaffRequiredMixin
from accounts.models import User
from stagger.urls import urlpatterns as project_urlpatterns


class StaffOnlyView(StaffRequiredMixin, View):
    """Throwaway page for privileged users and administrators."""

    def get(self, request):
        """Answer with plain text so the tests can tell the view really ran."""
        return HttpResponse("staff page")


class AdminOnlyView(AdministratorRequiredMixin, View):
    """Throwaway page for administrators only."""

    def get(self, request):
        """Answer with plain text so the tests can tell the view really ran."""
        return HttpResponse("admin page")


# Used instead of the project's URL table while these tests run: the two
# throwaway pages, then everything the real site has.
urlpatterns = [
    path("staff-only/", StaffOnlyView.as_view(), name="staff-only"),
    path("admin-only/", AdminOnlyView.as_view(), name="admin-only"),
] + project_urlpatterns


@override_settings(ROOT_URLCONF=__name__)
class RoleMixinTests(TestCase):
    """Who gets in, who is sent to log in, and who is refused."""

    def login_as(self, role, **extra):
        """Create a user with the given role and log the test client in as them."""
        user = User.objects.create_user(username=f"{role}-person", role=role, **extra)
        # force_login skips the password check; we test roles, not passwords.
        self.client.force_login(user)
        return user

    def test_anonymous_redirects_to_login_with_next(self):
        """A visitor who is not logged in is sent to log in, then back again."""
        response = self.client.get("/admin-only/")
        self.assertRedirects(response, reverse("login") + "?next=/admin-only/")
        response = self.client.get("/staff-only/")
        self.assertRedirects(response, reverse("login") + "?next=/staff-only/")

    def test_user_gets_403_on_admin_view(self):
        """A plain customer is refused on both protected pages."""
        self.login_as(User.Role.USER)
        self.assertEqual(self.client.get("/admin-only/").status_code, 403)
        self.assertEqual(self.client.get("/staff-only/").status_code, 403)

    def test_refusal_shows_the_custom_403_page(self):
        """The refusal uses our own 403.html, not Django's bare one."""
        self.login_as(User.Role.USER)
        response = self.client.get("/admin-only/")
        self.assertTemplateUsed(response, "403.html")

    def test_privileged_gets_403_on_admin_only_view(self):
        """A privileged user may not open administrator-only pages."""
        self.login_as(User.Role.PRIVILEGED)
        self.assertEqual(self.client.get("/admin-only/").status_code, 403)

    def test_privileged_allowed_on_staff_view(self):
        """A privileged user may open staff pages."""
        self.login_as(User.Role.PRIVILEGED)
        response = self.client.get("/staff-only/")
        self.assertContains(response, "staff page")

    def test_admin_allowed_everywhere(self):
        """An administrator may open both kinds of page."""
        self.login_as(User.Role.ADMIN)
        self.assertContains(self.client.get("/staff-only/"), "staff page")
        self.assertContains(self.client.get("/admin-only/"), "admin page")

    def test_superuser_with_user_role_gets_403(self):
        """Django's own flags do not open our pages; only the role does."""
        self.login_as(User.Role.USER, is_superuser=True, is_staff=True)
        self.assertEqual(self.client.get("/admin-only/").status_code, 403)
        self.assertEqual(self.client.get("/staff-only/").status_code, 403)

    def test_deactivated_admin_is_sent_to_login(self):
        """Switching an account off locks it out, even in the middle of a session."""
        user = self.login_as(User.Role.ADMIN)
        user.is_active = False
        user.save()
        # Django now treats the session as anonymous, so the mixin redirects.
        response = self.client.get("/admin-only/")
        self.assertRedirects(response, reverse("login") + "?next=/admin-only/")
