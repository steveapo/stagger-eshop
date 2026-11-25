"""Tests for registration, login, logout, profile and password change."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()

# A password that passes every validator in AUTH_PASSWORD_VALIDATORS.
STRONG_PASSWORD = "plum-Switch-42-lubed"


def registration_data(**overrides):
    """Return valid POST data for the registration form, with optional changes."""
    data = {
        "username": "maria",
        "email": "maria@example.com",
        "first_name": "Maria",
        "last_name": "Pappa",
        "password1": STRONG_PASSWORD,
        "password2": STRONG_PASSWORD,
    }
    data.update(overrides)
    return data


class RegistrationTests(TestCase):
    """The register page creates plain USER accounts and validates its input."""

    def test_register_creates_user_role_user(self):
        """A valid form creates the account with role USER and logs the person in."""
        response = self.client.post(reverse("register"), registration_data())

        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)
        user = User.objects.get(username="maria")
        self.assertEqual(user.role, User.Role.USER)
        self.assertEqual(user.email, "maria@example.com")
        self.assertEqual(user.first_name, "Maria")
        # The password is stored hashed, never as typed.
        self.assertNotEqual(user.password, STRONG_PASSWORD)
        self.assertTrue(user.check_password(STRONG_PASSWORD))
        # The session now belongs to the new user.
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_duplicate_email_rejected(self):
        """An email already in use is refused, whatever its letter case."""
        User.objects.create_user("first", email="maria@example.com", password=STRONG_PASSWORD)

        response = self.client.post(
            reverse("register"), registration_data(email="MARIA@Example.com")
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="maria").exists())

    def test_weak_password_rejected(self):
        """A short, common password fails the strength rules."""
        response = self.client.post(
            reverse("register"),
            registration_data(password1="12345", password2="12345"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("password2", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="maria").exists())

    def test_register_cannot_set_role_via_post(self):
        """Extra role and staff fields in the POST are ignored."""
        self.client.post(
            reverse("register"),
            registration_data(role="admin", is_staff="on", is_superuser="on"),
        )

        user = User.objects.get(username="maria")
        self.assertEqual(user.role, User.Role.USER)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_register_requires_email_and_names(self):
        """Email, first name and last name are required fields."""
        response = self.client.post(
            reverse("register"),
            registration_data(email="", first_name="", last_name=""),
        )

        errors = response.context["form"].errors
        self.assertIn("email", errors)
        self.assertIn("first_name", errors)
        self.assertIn("last_name", errors)

    def test_register_errors_are_tied_to_their_field(self):
        """The error list has an id and the input points at it with aria-describedby."""
        response = self.client.post(reverse("register"), registration_data(email=""))

        self.assertContains(response, 'id="id_email_error"')
        self.assertContains(response, 'aria-describedby="id_email_error"')


class LoginLogoutTests(TestCase):
    """Login follows safe redirects only; logout needs a POST and goes home."""

    @classmethod
    def setUpTestData(cls):
        """Create one account that every test in this class can log in with."""
        cls.user = User.objects.create_user("nikos", password=STRONG_PASSWORD)

    def login_post(self, next_url=None):
        """POST correct credentials to the login page, optionally with ?next=."""
        url = reverse("login")
        if next_url is not None:
            url += "?next=" + next_url
        return self.client.post(url, {"username": "nikos", "password": STRONG_PASSWORD})

    def test_login_redirects_to_dashboard_by_default(self):
        """Without a next parameter the person lands on the dashboard."""
        response = self.login_post()

        self.assertRedirects(response, reverse("dashboard"))

    def test_login_redirects_to_next(self):
        """After login the person returns to the page they first asked for."""
        response = self.login_post(next_url=reverse("register"))

        self.assertRedirects(response, reverse("register"), fetch_redirect_response=False)

    def test_login_ignores_external_next(self):
        """A next that points at another site is not followed (open redirect)."""
        response = self.login_post(next_url="https://evil.example.com/steal")

        self.assertRedirects(response, reverse("dashboard"))

    def test_login_wrong_password_shows_error(self):
        """Wrong credentials re-show the form with an error and no session."""
        response = self.client.post(
            reverse("login"), {"username": "nikos", "password": "not-the-password"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].non_field_errors())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_redirects_home(self):
        """A POST to logout ends the session and goes to the home page."""
        self.client.force_login(self.user)

        response = self.client.post(reverse("logout"))

        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_rejects_get(self):
        """A plain link (GET) must not log anyone out: 405 and still logged in."""
        self.client.force_login(self.user)

        response = self.client.get(reverse("logout"))

        self.assertEqual(response.status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)

    def test_dashboard_requires_login(self):
        """An anonymous visitor is sent to the login page, with next set."""
        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(
            response, reverse("login") + "?next=" + reverse("dashboard")
        )
