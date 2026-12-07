"""Tests for the seed_demo management command."""

import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from catalog.management.commands.seed_demo import DEMO_PASSWORD, DEMO_USERS, is_demo_file
from catalog.models import Brand, Category, Product, ProductImage
from engagement.models import ProductView, Rating, SearchLog, WishlistItem
from orders.models import Order, OrderItem

User = get_user_model()

# The seed saves its pictures through the default storage; in the tests
# they go to a throwaway folder instead of media/.
MEDIA_DIR = tempfile.mkdtemp()

# Every kind of row the seed writes.
SEEDED = [Category, Brand, Product, ProductImage, User, Order, OrderItem,
          Rating, SearchLog, ProductView, WishlistItem]


def seed():
    """Run the command the way the terminal would, without printing."""
    call_command("seed_demo", verbosity=0)


def counts():
    """How many rows of each seeded kind exist right now."""
    return {model.__name__: model.objects.count() for model in SEEDED}


@override_settings(MEDIA_ROOT=MEDIA_DIR)
class SeedDemoTests(TestCase):
    """The seed fills an empty database with a usable demo shop."""

    @classmethod
    def tearDownClass(cls):
        """Remove the throwaway upload folder."""
        super().tearDownClass()
        shutil.rmtree(MEDIA_DIR, ignore_errors=True)

    def test_seed_creates_minimum_data(self):
        """Enough categories and products, and every demo user with its role."""
        seed()
        top_level = Category.objects.filter(parent__isnull=True)
        self.assertGreaterEqual(top_level.count(), 3)
        for category in top_level:
            self.assertTrue(category.children.exists(), f"{category} has no sub-category")
        self.assertGreaterEqual(Product.objects.count(), 20)
        for username, (role, _) in DEMO_USERS.items():
            user = User.objects.get(username=username)
            self.assertEqual(user.role, role)
            self.assertTrue(user.check_password(DEMO_PASSWORD))

    def test_seed_twice_adds_no_duplicates(self):
        """Running the seed a second time adds nothing and moves no stock."""
        seed()
        first = counts()
        stock = dict(Product.objects.values_list("slug", "stock"))
        seed()
        self.assertEqual(counts(), first)
        self.assertEqual(dict(Product.objects.values_list("slug", "stock")), stock)
        self.assertEqual(ProductImage.objects.count(), first["ProductImage"])

    def test_filters_have_something_to_narrow(self):
        """Several brands and colours, so the filters change the list."""
        seed()
        self.assertGreaterEqual(Brand.objects.filter(products__isnull=False).distinct().count(), 3)
        colours = set(Product.objects.exclude(colour="").values_list("colour", flat=True))
        self.assertGreaterEqual(len(colours), 4)

    def test_every_product_has_pictures(self):
        """A main picture for every active product, a gallery for the keyboards."""
        seed()
        for product in Product.objects.active():
            self.assertTrue(product.iso_image, f"{product} has no picture")
        for product in Product.objects.exclude(layout=""):
            gallery = product.images.all()
            self.assertGreaterEqual(gallery.count(), 2, f"{product} has no gallery")
            for picture in gallery:
                self.assertTrue(picture.image)
                self.assertTrue(picture.alt_text)

    def test_demo_activity_exists(self):
        """Orders in every status, ratings, searches, views and wishlists."""
        seed()
        user = User.objects.get(username="user_demo")
        statuses = set(Order.objects.filter(user=user).values_list("status", flat=True))
        self.assertEqual(statuses, {"pending", "shipped", "delivered", "cancelled"})
        for order in Order.objects.all():
            lines = order.items.all()
            self.assertTrue(lines)
            self.assertEqual(order.total, sum(line.price_snapshot * line.quantity for line in lines))
        self.assertTrue(Rating.objects.exclude(review="").exists())
        self.assertGreater(len(set(Rating.objects.values_list("stars", flat=True))), 3)
        self.assertGreater(SearchLog.objects.values("term").distinct().count(), 5)
        self.assertTrue(ProductView.objects.exists())
        self.assertTrue(WishlistItem.objects.filter(user=user).exists())
        # Backdated: the activity is spread over many days, not all "now".
        days = {view.viewed_at.date() for view in ProductView.objects.all()}
        self.assertGreater(len(days), 10)

    def test_seed_keeps_a_changed_password(self):
        """A second run must not reset a demo user's password."""
        seed()
        user = User.objects.get(username="user_demo")
        user.set_password("changed-by-the-owner")
        user.save()
        seed()
        user.refresh_from_db()
        self.assertTrue(user.check_password("changed-by-the-owner"))

    def test_seed_updates_products_of_the_first_seed_only(self):
        """A white Stagger product from the first seed gets its real traits;
        a product the owner edited keeps them."""
        stagger = Brand.objects.create(name="Stagger", slug="stagger")
        keycaps = Category.objects.create(name="Single Keycaps", slug="single-keycaps")
        old = {"price": "5.90", "brand": stagger, "category": keycaps, "colour": "white"}
        Product.objects.create(name="Step keycap", slug="step-keycap", **old)
        Product.objects.create(name="Reach keycap", slug="reach-keycap", **{**old, "colour": "red"})
        seed()
        self.assertEqual(Product.objects.get(slug="step-keycap").colour, "black")
        self.assertEqual(Product.objects.get(slug="reach-keycap").colour, "red")

    def test_seed_keeps_a_demo_customers_cart(self):
        """The demo orders go through checkout without emptying the cart."""
        from orders.services import add_to_cart

        product = Product.objects.create(
            name="Spare", slug="spare", price="1.00", stock=5,
            brand=Brand.objects.create(name="B", slug="b"),
            category=Category.objects.create(name="C", slug="c"),
        )
        user = User.objects.create_user("user_demo", password="x")
        add_to_cart(user, product, 2)
        seed()
        self.assertEqual(list(user.cart.items.values_list("product__slug", "quantity")), [("spare", 2)])

    def test_refresh_images_replaces_only_seeded_pictures(self):
        """--refresh-images swaps the seeded files and keeps an admin's own."""
        seed()
        mat = Product.objects.get(slug="desk-mat")
        old_mat = Path(mat.iso_image.path)
        keyboard = Product.objects.get(slug="field-60")
        old_gallery = [Path(p.image.path) for p in keyboard.images.all()]
        # An admin re-pictures the travel case and adds to the Field Work gallery.
        case = Product.objects.get(slug="travel-case")
        case.iso_image.save("my-photo.png", ContentFile(b"png"), save=True)
        work = Product.objects.get(slug="field-work")
        work_gallery = sorted(work.images.values_list("image", flat=True))
        extra = ProductImage(product=work, alt_text="Mine", order=9)
        extra.image.save("desk-shot.png", ContentFile(b"png"), save=True)

        # The old files are deleted after the commit; run those callbacks.
        with self.captureOnCommitCallbacks(execute=True):
            call_command("seed_demo", "--refresh-images", verbosity=0)

        mat.refresh_from_db()
        self.assertTrue(mat.iso_image)
        self.assertNotEqual(Path(mat.iso_image.path), old_mat)
        self.assertTrue(Path(mat.iso_image.path).exists())
        self.assertFalse(old_mat.exists(), "the old seeded file is deleted")
        self.assertEqual(keyboard.images.count(), len(old_gallery))
        self.assertFalse(any(path.exists() for path in old_gallery))
        case.refresh_from_db()
        self.assertEqual(case.iso_image.name, "products/iso/my-photo.png")
        self.assertTrue(Path(case.iso_image.path).exists())
        self.assertEqual(sorted(work.images.exclude(pk=extra.pk).values_list("image", flat=True)), work_gallery)

    def test_demo_file_names(self):
        """A seeded name is known with or without the random part a storage adds."""
        folder = "products/iso/"
        self.assertTrue(is_demo_file("products/iso/desk-mat.png", folder, "desk-mat"))
        self.assertTrue(is_demo_file("products/iso/desk-mat_Ab3dE9x.png", folder, "desk-mat"))
        blob = "https://x.public.blob.vercel-storage.com/products/iso/desk-mat-Q8f2kLm0aZpR4tY.png"
        self.assertTrue(is_demo_file(blob, folder, "desk-mat"))
        self.assertFalse(is_demo_file("products/iso/desk-mat-photo.png", folder, "desk-mat"))
        self.assertFalse(is_demo_file("products/iso/my-desk-mat.png", folder, "desk-mat"))
        self.assertFalse(is_demo_file("products/gallery/desk-mat.png", folder, "desk-mat"))
