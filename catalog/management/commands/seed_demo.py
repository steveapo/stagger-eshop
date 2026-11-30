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
    "Keyboards": ["Field 60", "Field Work"],
    "Keycaps": ["Single Keycaps", "Keycap Sets"],
    "Accessories": ["Comfort", "Spares and Tools", "Carry"],
}

# The shop sells its own things only, the ones the home page shows.
BRANDS = ["Stagger"]

# One row per product:
# (name, sub-category, price, stock, colour, layout, switch type, description).
# Layout and switch type are left empty where they do not apply.
PRODUCTS = [
    ("Field 60", "Field 60", "169.00", 14, "white", "60", "linear",
     "The magnetic gaming keyboard. You choose how deep a key goes before it fires, from 0.5 to 3.5 mm."),
    ("Field Work", "Field Work", "219.00", 8, "white", "", "tactile",
     "A split keyboard for people who write code all day. Two halves, set as far apart as your shoulders."),
    ("Grip keycap", "Single Keycaps", "4.90", 80, "white", "", "",
     "Raised dots that keep your fingertip planted on WASD."),
    ("Bar keycap", "Single Keycaps", "4.90", 60, "white", "", "",
     "A ridge near the front edge. Find W again without looking down."),
    ("Step keycap", "Single Keycaps", "5.90", 45, "white", "", "",
     "A Caps Lock cut low next to A. Slip onto it and nothing happens."),
    ("Arc keycap", "Single Keycaps", "6.90", 40, "white", "", "",
     "A rounded top for the space keys, right where your thumb lands sideways."),
    ("Reach keycap", "Single Keycaps", "5.90", 50, "white", "", "",
     "A taller Shift or Ctrl, so your pinky stops stretching."),
    ("Shell keycap", "Single Keycaps", "6.90", 35, "white", "", "",
     "A clear shell over a blue core. The letter is inside, so it can't rub off."),
    ("Front keycap", "Single Keycaps", "5.90", 55, "white", "", "",
     "Blank on top, letter on the front wall. Clean look, zero wear."),
    ("Grip set, WASD (4 caps)", "Keycap Sets", "16.90", 30, "white", "", "",
     "Four Grip caps for W, A, S and D."),
    ("Movement set (7 caps)", "Keycap Sets", "29.00", 18, "white", "", "",
     "Grip on WASD, plus one Bar, one Step and one Arc."),
    ("Shell set, full board (61 caps)", "Keycap Sets", "59.00", 0, "white", "", "",
     "A Shell cap for every key of Field 60."),
    ("Front set, full board (61 caps)", "Keycap Sets", "54.00", 7, "white", "", "",
     "A Front cap for every key of Field 60."),
    ("Wrist rest", "Comfort", "24.90", 22, "white", "", "",
     "A soft pad, level with the front of the case. Wrists flat, no ache."),
    ("Desk mat", "Comfort", "19.90", 26, "white", "", "",
     "Cloth on rubber. The board stays put when the round gets sweaty."),
    ("Magnetic switches (x10)", "Spares and Tools", "12.90", 40, "white", "", "linear",
     "Spares you pull out by hand. No soldering, no tools."),
    ("Magnetic switches (x70)", "Spares and Tools", "69.00", 12, "white", "", "linear",
     "A full board of spares, with nine left over. No soldering, no tools."),
    ("Keycap puller", "Spares and Tools", "5.90", 60, "white", "", "",
     "Lifts a cap straight up, so you don't bend the stem under it."),
    ("USB-C cable, 1.8 m", "Spares and Tools", "12.90", 50, "white", "", "",
     "The cable that comes in the box, as a spare."),
    ("Travel case", "Carry", "34.90", 15, "white", "", "",
     "A hard shell cut to the shape of Field 60. Throw it in a backpack."),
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
        for name, category, price, stock, colour, layout, switch, text in PRODUCTS:
            Product.objects.get_or_create(
                slug=slugify(name),
                defaults={
                    "name": name,
                    "description": text,
                    # Decimal from text keeps the price exact ("89.90").
                    "price": Decimal(price),
                    "stock": stock,
                    # Every product is the shop's own.
                    "brand": brands["Stagger"],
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
