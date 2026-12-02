"""Tests for the settings page: login, its sections, the sound switch."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class SettingsPageTests(TestCase):
    """The settings page at /accounts/settings/."""

    def setUp(self):
        self.user = User.objects.create_user(username="maria", password="x")

    def test_needs_login(self):
        """A visitor who is not logged in is sent to the login page."""
        response = self.client.get(reverse("settings"))

        self.assertRedirects(response, f"{reverse('login')}?next={reverse('settings')}")

    def test_shows_the_sections(self):
        """Sound, Account and Password, with links to the real pages."""
        self.client.force_login(self.user)
        response = self.client.get(reverse("settings"))

        self.assertEqual(response.status_code, 200)
        for title in ["Sound", "Account", "Password"]:
            self.assertContains(response, f">{title}</h2>")
        self.assertContains(response, f'href="{reverse("profile")}"')
        self.assertContains(response, f'href="{reverse("password_change")}"')

    def test_has_the_sound_switch(self):
        """A switch with a visible label, driven by clack.js, and a no-JS note."""
        self.client.force_login(self.user)
        response = self.client.get(reverse("settings"))
        html = response.content.decode()

        self.assertIn('role="switch"', html)
        self.assertIn('aria-labelledby="sound-label"', html)
        self.assertIn('id="sound-label"', html)
        # Two controls drive the same choice: the speaker and the switch.
        self.assertEqual(html.count("data-sound-toggle"), 2)
        self.assertContains(response, "<noscript>")

    def test_account_menu_links_here_and_marks_it(self):
        """The menu's Settings item opens this page and is marked current."""
        self.client.force_login(self.user)
        response = self.client.get(reverse("settings"))
        menu = response.content.decode().split('id="account-menu"')[1].split("</ul>")[0]

        self.assertIn(f'href="{reverse("settings")}" aria-current="page"', menu)
