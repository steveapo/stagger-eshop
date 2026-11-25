"""Tests for the seed_demo management command."""

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from catalog.management.commands.seed_demo import DEMO_PASSWORD
from catalog.models import Brand, Category, Product

User = get_user_model()


def seed():
    """Run the command the way the terminal would, without printing."""
    call_command("seed_demo", verbosity=0)


def counts():
    """How many rows of each seeded kind exist right now."""
    return (
        Category.objects.count(),
        Brand.objects.count(),
        Product.objects.count(),
        User.objects.count(),
    )


class SeedDemoTests(TestCase):
    """The seed fills an empty database with a usable demo shop."""

    def test_seed_creates_minimum_data(self):
        """Enough categories and products, and one demo user per role."""
        seed()
        top_level = Category.objects.filter(parent__isnull=True)
        self.assertGreaterEqual(top_level.count(), 3)
        for category in top_level:
            self.assertTrue(category.children.exists(), f"{category} has no sub-category")
        self.assertGreaterEqual(Product.objects.count(), 20)
        expected_roles = {
            "admin_demo": User.Role.ADMIN,
            "staff_demo": User.Role.PRIVILEGED,
            "user_demo": User.Role.USER,
        }
        for username, role in expected_roles.items():
            user = User.objects.get(username=username)
            self.assertEqual(user.role, role)
            self.assertTrue(user.check_password(DEMO_PASSWORD))

    def test_seed_is_idempotent(self):
        """Running the seed a second time adds nothing."""
        seed()
        first = counts()
        seed()
        self.assertEqual(counts(), first)

    def test_seed_keeps_a_changed_password(self):
        """A second run must not reset a demo user's password."""
        seed()
        user = User.objects.get(username="user_demo")
        user.set_password("changed-by-the-owner")
        user.save()
        seed()
        user.refresh_from_db()
        self.assertTrue(user.check_password("changed-by-the-owner"))
