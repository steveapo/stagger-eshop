"""Tests for the home page."""

from django.test import SimpleTestCase
from django.urls import reverse


class HomePageHeroTests(SimpleTestCase):
    def test_home_contains_iso_hero_with_text_description_and_all_layers(self):
        response = self.client.get(reverse("home"), secure=True)
        self.assertTemplateUsed(response, "catalog/home.html")
        self.assertTemplateUsed(response, "catalog/_iso_hero.html")

        # The figure is the hook for the script and names its description.
        self.assertContains(
            response,
            '<figure class="iso-hero" data-iso-hero aria-labelledby="iso-hero-text">',
            count=1,
        )
        # The description is real text, so it is read out by screen readers
        # and still shows when images are switched off.
        self.assertContains(response, '<figcaption id="iso-hero-text"', count=1)
        self.assertContains(response, "exploded view")

        # Five layers, bottom to top, each decorative (empty alt).
        for name in ["case", "pcb", "plate", "switches", "keycaps"]:
            self.assertContains(response, f"img/iso/{name}.svg", count=1)
        self.assertContains(response, 'class="iso-layer"', count=5)
        self.assertContains(response, 'alt=""', count=5)
        self.assertContains(response, "data-z=", count=5)

        # The page has exactly one main heading.
        self.assertContains(response, "<h1", count=1)
