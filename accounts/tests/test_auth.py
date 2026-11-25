"""Tests for registration, login, logout, profile and password change."""

from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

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


def png_upload(name="avatar.png", padding=0):
    """Return a real one-pixel PNG as an uploaded file.

    padding adds that many extra bytes after the image data: the file is
    still a valid PNG, only bigger, which lets a test go over the size limit.
    """
    buffer = BytesIO()
    Image.new("RGB", (1, 1), "white").save(buffer, format="PNG")
    content = buffer.getvalue() + b"\0" * padding
    return SimpleUploadedFile(name, content, content_type="image/png")


class ProfileTests(TestCase):
    """The profile page edits the logged-in user and nobody else."""

    @classmethod
    def setUpTestData(cls):
        """Create two accounts: the one who edits and one who must stay untouched."""
        cls.user = User.objects.create_user(
            "eleni", email="eleni@example.com", password=STRONG_PASSWORD
        )
        cls.other = User.objects.create_user(
            "petros", email="petros@example.com", password=STRONG_PASSWORD,
            first_name="Petros", city="Patras",
        )

    def profile_data(self, **overrides):
        """Return valid POST data for the profile form, with optional changes."""
        data = {
            "first_name": "Eleni",
            "last_name": "Georgiou",
            "email": "eleni@example.com",
            "phone": "2101234567",
            "address_line": "Ermou 1",
            "city": "Athens",
            "postcode": "10563",
        }
        data.update(overrides)
        return data

    def test_profile_requires_login(self):
        """An anonymous visitor is sent to the login page, for GET and for POST."""
        login_url = reverse("login") + "?next=" + reverse("profile")

        self.assertRedirects(self.client.get(reverse("profile")), login_url)
        self.assertRedirects(
            self.client.post(reverse("profile"), self.profile_data()), login_url
        )

    def test_profile_edits_only_own_data(self):
        """Saving changes the logged-in user; ids in the POST cannot aim elsewhere."""
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("profile"),
            # Attempts to point the edit at the other account are ignored.
            self.profile_data(id=self.other.pk, pk=self.other.pk, username="petros"),
        )

        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.city, "Athens")
        self.assertEqual(self.user.last_name, "Georgiou")
        self.assertEqual(self.user.username, "eleni")
        self.other.refresh_from_db()
        self.assertEqual(self.other.first_name, "Petros")
        self.assertEqual(self.other.city, "Patras")
        self.assertEqual(self.other.email, "petros@example.com")

    def test_profile_cannot_set_role_via_post(self):
        """Extra role and staff fields in the POST are ignored here too."""
        self.client.force_login(self.user)

        self.client.post(
            reverse("profile"),
            self.profile_data(role="admin", is_staff="on", is_superuser="on"),
        )

        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.USER)
        self.assertFalse(self.user.is_staff)
        self.assertFalse(self.user.is_superuser)

    def test_profile_rejects_email_of_another_account(self):
        """Changing to an email someone else uses is refused, ignoring case."""
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("profile"), self.profile_data(email="PETROS@example.com")
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "eleni@example.com")

    def test_profile_accepts_avatar_image(self):
        """A small real image is saved as the avatar."""
        self.client.force_login(self.user)

        # Uploaded files go to a throwaway folder, not the project's media/.
        with TemporaryDirectory() as media_root, self.settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                reverse("profile"), self.profile_data(avatar=png_upload())
            )

            self.assertRedirects(response, reverse("profile"))
            self.user.refresh_from_db()
            self.assertTrue(self.user.avatar.name.startswith("avatars/"))

    def test_profile_rejects_avatar_that_is_not_an_image(self):
        """A text file renamed to .png is refused."""
        self.client.force_login(self.user)
        fake = SimpleUploadedFile("avatar.png", b"not an image", content_type="image/png")

        response = self.client.post(reverse("profile"), self.profile_data(avatar=fake))

        self.assertEqual(response.status_code, 200)
        self.assertIn("avatar", response.context["form"].errors)

    def test_profile_rejects_avatar_over_4mb(self):
        """An image bigger than 4 MB is refused with a clear message."""
        self.client.force_login(self.user)
        too_big = png_upload(padding=4 * 1024 * 1024)

        response = self.client.post(reverse("profile"), self.profile_data(avatar=too_big))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["form"].errors["avatar"],
            ["The image is too large. The limit is 4 MB."],
        )
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)


class PasswordChangeTests(TestCase):
    """The password page needs a login and the current password."""

    NEW_PASSWORD = "walnut-Keycap-77-thock"

    def setUp(self):
        """Create a fresh account for each test, since tests change its password."""
        self.user = User.objects.create_user("dimitra", password=STRONG_PASSWORD)

    def change_password(self, old_password):
        """POST the password form with the given current password."""
        return self.client.post(
            reverse("password_change"),
            {
                "old_password": old_password,
                "new_password1": self.NEW_PASSWORD,
                "new_password2": self.NEW_PASSWORD,
            },
        )

    def test_password_change_requires_login(self):
        """An anonymous visitor is sent to the login page."""
        response = self.client.get(reverse("password_change"))

        self.assertRedirects(
            response, reverse("login") + "?next=" + reverse("password_change")
        )

    def test_password_change_updates_password(self):
        """With the right current password the new one is stored; back to profile."""
        self.client.force_login(self.user)

        response = self.change_password(STRONG_PASSWORD)

        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.NEW_PASSWORD))
        # The person stays logged in after changing their password.
        self.assertIn("_auth_user_id", self.client.session)

    def test_password_change_needs_current_password(self):
        """A wrong current password changes nothing."""
        self.client.force_login(self.user)

        response = self.change_password("not-the-password")

        self.assertEqual(response.status_code, 200)
        self.assertIn("old_password", response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(STRONG_PASSWORD))
