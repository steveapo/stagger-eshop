"""Tests for the catalog data migrations."""

from importlib import import_module

from django.apps import apps
from django.test import TestCase

from catalog.models import Brand, Category, Product

fix_depth = import_module("catalog.migrations.0002_field60_press_depth").fix_depth


class Field60DepthMigrationTests(TestCase):
    """0002 updates the old seeded text and nothing an admin rewrote."""

    def make(self, slug, description):
        """Save one keyboard with the given slug and description."""
        brand, _ = Brand.objects.get_or_create(name="Stagger", slug="stagger")
        category, _ = Category.objects.get_or_create(name="Field 60", slug="field-60-cat")
        return Product.objects.create(
            name=slug, slug=slug, description=description,
            price="169.00", brand=brand, category=category,
        )

    def test_replaces_old_range_and_leaves_edited_text(self):
        old = self.make("field-60", "Fires from 0.5 to 3.5 mm.")
        fix_depth(apps, None)
        old.refresh_from_db()
        self.assertEqual(old.description, "Fires from 0.1 to 4.0 mm.")

        old.description = "Rewritten by an admin."
        old.save()
        other = self.make("field-work", "Fires from 0.5 to 3.5 mm.")
        fix_depth(apps, None)
        old.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(old.description, "Rewritten by an admin.")
        self.assertEqual(other.description, "Fires from 0.5 to 3.5 mm.")
