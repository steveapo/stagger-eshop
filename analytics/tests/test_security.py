"""Security tests for the administrator analytics pages.

The numbers here (revenue, sign-ups, what people search for) are business
data, so both the page and the JSON endpoint behind it are for the
administrator role only.
"""

import unittest

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import User


@override_settings(SECURE_SSL_REDIRECT=False)
class AnalyticsAccessTests(TestCase):
    """Who can read the statistics, and what odd dates do to the page."""

    def setUp(self):
        """A client that reports a crash as a 500 answer instead of raising."""
        self.client = Client(raise_request_exception=False)

    def test_json_endpoint_is_as_closed_as_the_page(self):
        """Attack: skipping the page and asking the JSON address directly.

        Hiding a link is not protection: the endpoint checks the role itself.
        No statistics appear in any refusal.
        """
        url = reverse("analytics_stats")
        self.assertEqual(self.client.get(url).status_code, 302)
        for role in (User.Role.USER, User.Role.PRIVILEGED):
            with self.subTest(role=role):
                self.client.force_login(
                    User.objects.create_user(username=f"{role}-person", role=role)
                )
                response = self.client.get(url)
                self.assertEqual(response.status_code, 403)
                self.assertNotContains(response, "revenue", status_code=403)

    def test_statistics_do_not_name_customers(self):
        """Attack surface: personal data leaking into the dashboard's numbers.

        The JSON holds totals and product, category and search names; it
        must not hold any account's username or email.
        """
        User.objects.create_user(username="ann-private", email="ann@private.example")
        self.client.force_login(
            User.objects.create_user(username="owner", role=User.Role.ADMIN)
        )
        response = self.client.get(reverse("analytics_stats"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "ann-private")
        self.assertNotContains(response, "ann@private.example")

    @unittest.expectedFailure  # analytics/views.py: default period underflows near year 1 (backend)
    def test_date_at_the_edge_of_the_calendar_does_not_crash(self):
        """Attack: ?to=0001-01-05, a valid date that breaks the default period.

        Expected to fail today. With no "from", the view takes "to" minus
        30 days, which falls before year 1; Python raises OverflowError and
        the administrator gets a 500 instead of the page.
        """
        self.client.force_login(
            User.objects.create_user(username="owner", role=User.Role.ADMIN)
        )
        for name in ("analytics_dashboard", "analytics_stats"):
            response = self.client.get(reverse(name), {"to": "0001-01-05"})
            self.assertEqual(response.status_code, 200)
