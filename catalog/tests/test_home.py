"""Tests for the home page."""

from django.test import SimpleTestCase
from django.urls import reverse


class HomePageTests(SimpleTestCase):
    def test_home_page_loads_with_one_main_heading(self):
        # secure=True: the site may redirect http to https.
        response = self.client.get(reverse("home"), secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/home.html")
        # The page has exactly one main heading.
        self.assertContains(response, "<h1", count=1)
