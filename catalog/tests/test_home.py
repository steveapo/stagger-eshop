"""Tests for the home page."""

from django.test import SimpleTestCase
from django.urls import reverse


class HomePageTests(SimpleTestCase):
    def setUp(self):
        # secure=True: the site may redirect http to https.
        self.response = self.client.get(reverse("home"), secure=True)

    def test_home_page_loads_with_one_main_heading(self):
        self.assertEqual(self.response.status_code, 200)
        self.assertTemplateUsed(self.response, "catalog/home.html")
        # The page has exactly one main heading.
        self.assertContains(self.response, "<h1", count=1)

    def test_hero_shows_the_keyboard_drawing_with_a_text_description(self):
        self.assertContains(self.response, '<figure class="hero-figure">', count=1)
        # No visible caption: the picture's alt text describes it in words,
        # so screen readers still read out what it shows.
        self.assertNotContains(self.response, "<figcaption")
        self.assertContains(
            self.response,
            'img/keyboard-60.svg" alt="A 60% mechanical keyboard with a split space bar',
            count=1,
        )

    def test_hero_actions_and_no_small_labels(self):
        self.assertContains(self.response, "Track my order", count=1)
        # "Track my order" leads to the list of the visitor's orders.
        self.assertContains(self.response, 'href="%s"' % reverse("order_list"))
        # The small labels above headings were removed from the page.
        self.assertNotContains(self.response, "eyebrow")
