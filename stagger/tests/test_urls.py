"""Tests for the root URL table."""

from django.test import SimpleTestCase
from django.urls import reverse


class HomePageTests(SimpleTestCase):
    def test_home_page_is_served(self):
        # secure=True makes the test client use https, so the result is the
        # same whether or not the HTTPS redirect is switched on.
        response = self.client.get(reverse("home"), secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="main"')
