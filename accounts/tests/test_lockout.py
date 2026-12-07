"""Tests for the login lockout (accounts/lockout.py)."""

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.lockout import (
    ADMIN_INVALID_LOGIN_MESSAGE,
    INVALID_LOGIN_MESSAGE,
    LOCKED_MESSAGE,
    LOCKOUT_TIME,
    MAX_FAILED_LOGINS,
)
from accounts.models import LoginAttempt, User

PASSWORD = "correct-horse-battery-9"


@override_settings(SECURE_SSL_REDIRECT=False)
class LoginLockoutTests(TestCase):
    """Five wrong passwords close the login of that username for 15 minutes."""

    def setUp(self):
        self.ann = User.objects.create_user("ann", "ann@example.com", PASSWORD)
        self.bob = User.objects.create_user("bob", "bob@example.com", PASSWORD)

    def login(self, username, password=PASSWORD, url_name="login"):
        """Post the login form and return the response."""
        return self.client.post(
            reverse(url_name), {"username": username, "password": password}
        )

    def fail_login(self, username, times=MAX_FAILED_LOGINS):
        """Send a wrong password for this username a number of times."""
        for _ in range(times):
            self.login(username, "wrong-password")

    def test_login_is_locked_after_the_limit(self):
        self.fail_login("ann")
        response = self.login("ann", "wrong-password")
        self.assertContains(response, LOCKED_MESSAGE)
        # Attempts made while locked are refused, not counted.
        self.assertEqual(LoginAttempt.objects.get(username="ann").failures, MAX_FAILED_LOGINS)

    def test_one_failure_below_the_limit_does_not_lock(self):
        self.fail_login("ann", MAX_FAILED_LOGINS - 1)
        self.assertEqual(self.login("ann").status_code, 302)

    def test_correct_password_is_refused_while_locked(self):
        self.fail_login("ann")
        response = self.login("ann")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, LOCKED_MESSAGE)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_login_opens_again_after_the_lockout_time(self):
        self.fail_login("ann")
        # Move the stored time back instead of waiting 15 minutes.
        LoginAttempt.objects.filter(username="ann").update(
            last_failure=timezone.now() - LOCKOUT_TIME
        )
        self.assertEqual(self.login("ann").status_code, 302)

    def test_old_failures_do_not_add_up(self):
        self.fail_login("ann", MAX_FAILED_LOGINS - 1)
        LoginAttempt.objects.filter(username="ann").update(
            last_failure=timezone.now() - LOCKOUT_TIME
        )
        self.fail_login("ann", 1)
        self.assertEqual(LoginAttempt.objects.get(username="ann").failures, 1)

    def test_successful_login_clears_the_count(self):
        self.fail_login("ann", MAX_FAILED_LOGINS - 1)
        self.assertEqual(self.login("ann").status_code, 302)
        self.assertFalse(LoginAttempt.objects.filter(username="ann").exists())

    def test_empty_password_does_not_clear_the_count(self):
        self.fail_login("ann", MAX_FAILED_LOGINS - 1)
        self.login("ann", "")
        self.assertEqual(
            LoginAttempt.objects.get(username="ann").failures, MAX_FAILED_LOGINS - 1
        )

    def test_unknown_username_is_locked_the_same_way(self):
        """A name with no account gets the same message as a real one."""
        self.fail_login("nobody")
        self.fail_login("ann")
        fake = self.login("nobody", "wrong-password")
        real = self.login("ann", "wrong-password")
        self.assertContains(fake, LOCKED_MESSAGE)
        self.assertEqual(
            fake.context["form"].non_field_errors(),
            real.context["form"].non_field_errors(),
        )

    def test_username_letter_case_is_ignored(self):
        self.login("ANN", "wrong-password")
        self.login("Ann", "wrong-password")
        self.fail_login("ann", MAX_FAILED_LOGINS - 2)
        self.assertContains(self.login("aNN"), LOCKED_MESSAGE)
        self.assertEqual(LoginAttempt.objects.count(), 1)

    def test_other_users_are_not_affected(self):
        self.fail_login("ann")
        self.assertEqual(self.login("bob").status_code, 302)

    def test_admin_login_is_locked_too(self):
        """The /admin/ login uses the same counter as the site login."""
        self.ann.role = User.Role.ADMIN
        self.ann.is_staff = True
        self.ann.save()
        self.fail_login("ann")
        response = self.login("ann", url_name="admin:login")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, LOCKED_MESSAGE)

    def test_admin_login_failures_are_counted(self):
        for _ in range(MAX_FAILED_LOGINS):
            self.login("ann", "wrong-password", url_name="admin:login")
        self.assertContains(self.login("ann"), LOCKED_MESSAGE)


@override_settings(SECURE_SSL_REDIRECT=False)
class InvalidLoginMessageTests(TestCase):
    """A wrong login says plainly that both fields are case-sensitive."""

    def setUp(self):
        User.objects.create_user("ann", "ann@example.com", PASSWORD)

    def login(self, username, password, url_name="login"):
        return self.client.post(
            reverse(url_name), {"username": username, "password": password}
        )

    def test_site_login_shows_the_new_text(self):
        response = self.login("ann", "wrong-password")
        self.assertContains(response, INVALID_LOGIN_MESSAGE)
        self.assertNotContains(response, "may be case-sensitive")

    def test_username_in_other_case_is_refused(self):
        """The message is true: "Ann" is not "ann", even with the right password."""
        response = self.login("Ann", PASSWORD)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, INVALID_LOGIN_MESSAGE)

    def test_password_in_other_case_is_refused(self):
        response = self.login("ann", PASSWORD.upper())
        self.assertContains(response, INVALID_LOGIN_MESSAGE)

    def test_admin_login_shows_the_new_text(self):
        response = self.login("ann", "wrong-password", url_name="admin:login")
        self.assertContains(response, ADMIN_INVALID_LOGIN_MESSAGE)
        self.assertNotContains(response, "may be case-sensitive")
