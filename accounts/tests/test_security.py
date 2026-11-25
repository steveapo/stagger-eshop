"""Security tests for accounts: who can become what, and whose data is shown.

The rule of the site: what a person may do is decided by the role field of
their account, and only an administrator can change a role (on
/manage/users/). Nobody can pick their own role.
"""

import unittest

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import User

PASSWORD = "correct-horse-battery-9"


@override_settings(SECURE_SSL_REDIRECT=False)
class PrivilegeEscalationTests(TestCase):
    """A customer tries to give themselves more rights through a form."""

    def test_role_posted_to_register_is_ignored(self):
        """Attack: adding role=admin (and Django's own flags) to the sign-up form.

        The form lists its fields one by one and role is not among them, so
        the new account is a plain customer whatever else was sent.
        """
        response = self.client.post(
            reverse("register"),
            {
                "username": "mallory",
                "email": "mallory@example.com",
                "first_name": "Mal",
                "last_name": "Lory",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "role": User.Role.ADMIN,
                "is_staff": "on",
                "is_superuser": "on",
                "is_active": "on",
            },
        )
        self.assertRedirects(response, reverse("dashboard"))
        mallory = User.objects.get(username="mallory")
        self.assertEqual(mallory.role, User.Role.USER)
        self.assertFalse(mallory.is_staff)
        self.assertFalse(mallory.is_superuser)

    def test_role_posted_to_profile_is_ignored(self):
        """Attack: adding role=admin, a new username or a password to the profile form.

        Only the listed profile fields are saved; the role, the flags, the
        username and the password stay as they were.
        """
        mallory = User.objects.create_user(username="mallory", password=PASSWORD)
        self.client.force_login(mallory)
        response = self.client.post(
            reverse("profile"),
            {
                "email": "mallory@example.com",
                "first_name": "Mal",
                "role": User.Role.ADMIN,
                "is_staff": "on",
                "is_superuser": "on",
                "username": "admin",
                "password": "hacked",
            },
        )
        self.assertRedirects(response, reverse("profile"))
        mallory.refresh_from_db()
        self.assertEqual(mallory.first_name, "Mal")  # the real fields were saved
        self.assertEqual(mallory.role, User.Role.USER)
        self.assertFalse(mallory.is_staff)
        self.assertFalse(mallory.is_superuser)
        self.assertEqual(mallory.username, "mallory")
        self.assertTrue(mallory.check_password(PASSWORD))

    def test_profile_form_cannot_be_aimed_at_another_account(self):
        """Attack: adding an id to the profile request to edit somebody else.

        The view always edits the logged-in person; an id in the query
        string or in the form is never read.
        """
        ann = User.objects.create_user(username="ann", email="ann@example.com")
        mallory = User.objects.create_user(username="mallory")
        self.client.force_login(mallory)
        self.client.post(
            reverse("profile") + f"?pk={ann.pk}&id={ann.pk}",
            {"email": "taken-over@example.com", "id": ann.pk, "pk": ann.pk},
        )
        ann.refresh_from_db()
        self.assertEqual(ann.email, "ann@example.com")

    def test_profile_page_shows_only_my_own_details(self):
        """Attack: reading another customer's address from the profile page."""
        User.objects.create_user(
            username="ann", email="ann@example.com", address_line="1 Secret Lane"
        )
        self.client.force_login(User.objects.create_user(username="mallory"))
        response = self.client.get(reverse("profile") + "?username=ann")
        self.assertNotContains(response, "Secret Lane")
        self.assertNotContains(response, "ann@example.com")


@override_settings(SECURE_SSL_REDIRECT=False)
class DjangoFlagsTests(TestCase):
    """Django's is_staff and is_superuser flags against the shop's role field."""

    def setUp(self):
        """An account with both Django flags, but the role of a customer."""
        self.flagged = User.objects.create_user(
            username="flagged", role=User.Role.USER, is_staff=True, is_superuser=True
        )
        self.client.force_login(self.flagged)

    def test_superuser_with_user_role_is_refused_on_staff_pages(self):
        """Attack: relying on Django's superuser flag to open the shop's staff pages.

        The role decides, the flags do not: every /manage/ and analytics
        page answers 403.
        """
        for name in (
            "manage_home",
            "manage_product_list",
            "manage_product_create",
            "manage_category_list",
            "manage_brand_list",
            "manage_user_list",
            "analytics_dashboard",
            "analytics_stats",
        ):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_superuser_with_user_role_cannot_promote_themselves(self):
        """Attack: the same account posting the "change role" form for itself."""
        response = self.client.post(
            reverse("manage_user_update", args=[self.flagged.pk]),
            {"role": User.Role.ADMIN},
        )
        self.assertEqual(response.status_code, 403)
        self.flagged.refresh_from_db()
        self.assertEqual(self.flagged.role, User.Role.USER)

    @unittest.expectedFailure  # /admin/ is gated by is_staff, not by role (foundation)
    def test_superuser_with_user_role_is_refused_on_django_admin(self):
        """Attack: going round the role rule through Django's built-in /admin/.

        Known weakness, so this test is expected to fail today: /admin/
        lets in whoever has is_staff, and a superuser can then edit any
        account there, their own role included.
        """
        response = self.client.get("/admin/")
        self.assertNotEqual(response.status_code, 200)


@override_settings(SECURE_SSL_REDIRECT=False)
class SessionTests(TestCase):
    """What a stolen or left-open session can still do."""

    def setUp(self):
        """One customer with a known password."""
        self.ann = User.objects.create_user(username="ann", password=PASSWORD)

    def test_password_change_needs_the_current_password(self):
        """Attack: somebody at an unlocked computer sets a new password.

        Without the current password the change is refused.
        """
        self.client.force_login(self.ann)
        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "a-wrong-guess",
                "new_password1": "attacker-chosen-77",
                "new_password2": "attacker-chosen-77",
            },
        )
        self.assertEqual(response.status_code, 200)  # the form again, with an error
        self.ann.refresh_from_db()
        self.assertTrue(self.ann.check_password(PASSWORD))

    def test_password_change_logs_out_every_other_browser(self):
        """Attack: a thief keeps using a stolen session after the owner reacts.

        Ann changes her password in her own browser. The session open in
        the thief's browser stops working at once; Ann stays logged in.
        """
        thief = Client()
        thief.force_login(self.ann)
        self.client.force_login(self.ann)
        self.client.post(
            reverse("password_change"),
            {
                "old_password": PASSWORD,
                "new_password1": PASSWORD + "-new",
                "new_password2": PASSWORD + "-new",
            },
        )
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.assertRedirects(
            thief.get(reverse("dashboard")),
            reverse("login") + "?next=" + reverse("dashboard"),
        )

    def test_logout_ends_the_session_on_the_server(self):
        """Attack: replaying the session cookie after its owner logged out.

        Logout deletes the session row, so a copy of the old cookie is
        worth nothing.
        """
        self.client.force_login(self.ann)
        old_cookie = self.client.cookies["sessionid"].value
        self.client.post(reverse("logout"))
        replay = Client()
        replay.cookies["sessionid"] = old_cookie
        self.assertEqual(replay.get(reverse("dashboard")).status_code, 302)

    def test_deactivated_account_cannot_log_in(self):
        """Attack: a banned customer logging in again with the right password."""
        self.ann.is_active = False
        self.ann.save()
        response = self.client.post(
            reverse("login"), {"username": "ann", "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_login_error_does_not_say_which_part_was_wrong(self):
        """Attack: finding out which usernames exist from the login error.

        A wrong password for a real account and a login for an account
        that does not exist give the same page.
        """
        real = self.client.post(reverse("login"), {"username": "ann", "password": "x"})
        fake = self.client.post(reverse("login"), {"username": "nobody", "password": "x"})
        self.assertEqual(
            real.context["form"].non_field_errors(),
            fake.context["form"].non_field_errors(),
        )

    def test_login_gives_the_browser_a_new_session(self):
        """Attack: session fixation, planting a known session id before the login.

        If the id stayed the same across the login, whoever planted it
        would be logged in too. Django swaps it for a fresh one.
        """
        session = self.client.session  # an anonymous session, as a visitor has
        session["seen"] = True
        session.save()
        before = self.client.cookies["sessionid"].value
        self.client.post(reverse("login"), {"username": "ann", "password": PASSWORD})
        self.assertNotEqual(self.client.cookies["sessionid"].value, before)

    @unittest.expectedFailure  # no limit on login attempts (backend, accounts)
    def test_many_wrong_passwords_lock_the_login(self):
        """Attack: brute force, trying one password after another for an account.

        Expected to fail today: nothing counts the failures, so after 30
        wrong guesses the next request is treated like the first. With a
        limit in place even the right password would be refused for a while.
        """
        for attempt in range(30):
            self.client.post(
                reverse("login"), {"username": "ann", "password": f"guess-{attempt}"}
            )
        response = self.client.post(
            reverse("login"), {"username": "ann", "password": PASSWORD}
        )
        self.assertNotEqual(response.status_code, 302)

    def test_password_is_stored_hashed(self):
        """Attack: reading passwords out of a stolen copy of the database."""
        self.ann.refresh_from_db()
        self.assertNotIn(PASSWORD, self.ann.password)
        self.assertTrue(self.ann.password.startswith(("pbkdf2_", "argon2", "bcrypt", "scrypt")))
