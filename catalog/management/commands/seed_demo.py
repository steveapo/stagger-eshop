"""Fills the database with a small demo shop.

Run it with:  python manage.py seed_demo

It is safe to run again: every row is looked up first (get_or_create) and
only created when missing, so a second run changes nothing. It creates no
image files; pages show a placeholder picture until real images are uploaded.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from catalog.models import Brand, Category, Product

# The one password shared by the three demo accounts. Demo data only:
# change it (or delete the accounts) on a site that real people use.
DEMO_PASSWORD = "stagger-demo-2026"

# username -> role value stored on the user (see accounts.models.User.Role).
DEMO_USERS = {
    "admin_demo": "admin",
    "staff_demo": "privileged",
    "user_demo": "user",
}

# Top-level category -> its sub-categories.
CATEGORIES = {
    "Keyboards": ["Prebuilt Keyboards", "DIY Kits"],
    "Switches": ["Linear Switches", "Tactile Switches", "Clicky Switches"],
    "Keycaps": ["PBT Keycaps", "ABS Keycaps"],
    "Accessories": ["Cables", "Tools"],
}

BRANDS = ["Keyforge", "Northcap", "Lumen", "Tactil", "Basalt"]

# One row per product:
# (name, brand, sub-category, price, stock, colour, layout, switch type).
# Layout and switch type are left empty where they do not apply.
PRODUCTS = [
    ("Alto 60", "Keyforge", "Prebuilt Keyboards", "89.90", 12, "black", "60", "linear"),
    ("Alto 65", "Keyforge", "Prebuilt Keyboards", "109.90", 9, "white", "65", "tactile"),
    ("Alto 75", "Keyforge", "Prebuilt Keyboards", "129.90", 7, "navy", "75", "linear"),
    ("Meridian TKL", "Basalt", "Prebuilt Keyboards", "149.00", 5, "grey", "tkl", "clicky"),
    ("Meridian Full", "Basalt", "Prebuilt Keyboards", "169.00", 4, "black", "full", "tactile"),
    ("Slate 65 Kit", "Basalt", "DIY Kits", "139.00", 6, "grey", "65", ""),
    ("Slate 75 Kit", "Basalt", "DIY Kits", "159.00", 3, "silver", "75", ""),
    ("Ember 60 Kit", "Keyforge", "DIY Kits", "99.00", 8, "red", "60", ""),
    ("Harbor TKL Kit", "Keyforge", "DIY Kits", "179.00", 0, "blue", "tkl", ""),
    ("Lumen Red (x70)", "Lumen", "Linear Switches", "24.90", 40, "red", "", "linear"),
    ("Lumen Ink (x70)", "Lumen", "Linear Switches", "34.90", 25, "black", "", "linear"),
    ("Tactil Brown (x70)", "Tactil", "Tactile Switches", "26.90", 35, "brown", "", "tactile"),
    ("Tactil Peak (x70)", "Tactil", "Tactile Switches", "38.90", 18, "purple", "", "tactile"),
    ("Lumen Blue (x70)", "Lumen", "Clicky Switches", "25.90", 30, "blue", "", "clicky"),
    ("Tactil Jade (x70)", "Tactil", "Clicky Switches", "36.90", 14, "green", "", "clicky"),
    ("Northcap Dune PBT", "Northcap", "PBT Keycaps", "59.00", 15, "beige", "", ""),
    ("Northcap Fjord PBT", "Northcap", "PBT Keycaps", "64.00", 11, "blue", "", ""),
    ("Northcap Mono PBT", "Northcap", "PBT Keycaps", "49.00", 20, "white", "", ""),
    ("Northcap Neon ABS", "Northcap", "ABS Keycaps", "79.00", 6, "pink", "", ""),
    ("Northcap Retro ABS", "Northcap", "ABS Keycaps", "84.00", 5, "grey", "", ""),
    ("Coiled Cable USB-C", "Basalt", "Cables", "29.00", 22, "black", "", ""),
    ("Braided Cable USB-C", "Basalt", "Cables", "14.90", 50, "white", "", ""),
    ("Switch Puller", "Keyforge", "Tools", "6.90", 60, "silver", "", ""),
    ("Lube Kit", "Tactil", "Tools", "19.90", 16, "clear", "", ""),
]


class Command(BaseCommand):
    """The `seed_demo` command (Django finds it by this file's name)."""

    help = "Create demo categories, brands, products and three demo users."

    # atomic: either the whole seed is written or, on an error, none of it.
    @transaction.atomic
    def handle(self, *args, **options):
        """Create everything in order: products need categories and brands."""
        subcategories = self.seed_categories()
        brands = self.seed_brands()
        self.seed_products(subcategories, brands)
        self.seed_users()
        # --verbosity 0 (used by the tests) keeps the command silent.
        if options["verbosity"] > 0:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Demo data ready: {Category.objects.count()} categories, "
                    f"{Product.objects.count()} products, {len(DEMO_USERS)} demo users."
                )
            )

    def seed_categories(self):
        """Create the category tree; return the sub-categories by name."""
        subcategories = {}
        for parent_name, child_names in CATEGORIES.items():
            # get_or_create returns (object, created); we only need the object.
            # Rows are found by slug; `defaults` is used only when creating.
            parent, _ = Category.objects.get_or_create(
                slug=slugify(parent_name), defaults={"name": parent_name}
            )
            for child_name in child_names:
                child, _ = Category.objects.get_or_create(
                    slug=slugify(child_name),
                    defaults={"name": child_name, "parent": parent},
                )
                subcategories[child_name] = child
        return subcategories

    def seed_brands(self):
        """Create the brands; return them by name."""
        brands = {}
        for name in BRANDS:
            brands[name], _ = Brand.objects.get_or_create(
                slug=slugify(name), defaults={"name": name}
            )
        return brands

    def seed_products(self, subcategories, brands):
        """Create one product per row of PRODUCTS."""
        for name, brand, category, price, stock, colour, layout, switch in PRODUCTS:
            Product.objects.get_or_create(
                slug=slugify(name),
                defaults={
                    "name": name,
                    "description": f"{name} by {brand}. Demo product.",
                    # Decimal from text keeps the price exact ("89.90").
                    "price": Decimal(price),
                    "stock": stock,
                    "brand": brands[brand],
                    "category": subcategories[category],
                    "colour": colour,
                    "layout": layout,
                    "switch_type": switch,
                },
            )

    def seed_users(self):
        """Create the three demo accounts, one per role."""
        User = get_user_model()
        for username, role in DEMO_USERS.items():
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"role": role, "email": f"{username}@example.com"},
            )
            if created:
                # set_password stores a hash, never the plain text. Only on
                # creation, so a password changed later is not reset.
                user.set_password(DEMO_PASSWORD)
                user.save()
