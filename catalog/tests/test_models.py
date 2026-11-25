"""Tests for the catalogue models: categories, brands and products."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from catalog.models import Brand, Category, Product, ProductImage, ProductLayer


def make_product(**changes):
    """Create a valid product; pass keyword arguments to change any field."""
    fields = {
        "name": "Alto 65",
        "slug": "alto-65",
        "price": Decimal("129.90"),
        "stock": 5,
    }
    fields.update(changes)
    if "brand" not in fields:
        fields["brand"] = Brand.objects.get_or_create(name="Keyforge", slug="keyforge")[0]
    if "category" not in fields:
        fields["category"] = Category.objects.get_or_create(
            name="Keyboards", slug="keyboards"
        )[0]
    return Product.objects.create(**fields)


class CategoryTests(TestCase):
    """Categories form a two-level tree through the parent link."""

    def test_category_parent_child(self):
        """A sub-category knows its parent and the parent lists its children."""
        parent = Category.objects.create(name="Keyboards", slug="keyboards")
        child = Category.objects.create(name="Kits", slug="kits", parent=parent)
        self.assertIsNone(parent.parent)
        self.assertEqual(child.parent, parent)
        self.assertEqual(list(parent.children.all()), [child])
        self.assertEqual(str(child), "Kits")


class ProductTests(TestCase):
    """Products carry the price, the stock and the filterable traits."""

    def test_product_str_and_slug_unique(self):
        """A product prints as its name, and two products cannot share a slug."""
        product = make_product()
        self.assertEqual(str(product), "Alto 65")
        # atomic(): the failed insert must not break the test's own transaction.
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_product(name="Another board")

    def test_new_product_defaults(self):
        """A new product is on sale, and its traits and image are optional."""
        product = make_product()
        self.assertTrue(product.is_active)
        self.assertIsNotNone(product.created_at)
        self.assertEqual(product.layout, "")
        self.assertFalse(product.iso_image)

    def test_active_hides_inactive_products(self):
        """active() returns only the products customers may see."""
        visible = make_product()
        make_product(name="Old board", slug="old-board", is_active=False)
        self.assertEqual(list(Product.objects.active()), [visible])

    def test_image_needs_alt_text(self):
        """Validation rejects a gallery image that screen readers cannot describe."""
        product = make_product()
        with self.assertRaises(ValidationError) as caught:
            ProductImage(product=product).full_clean()
        self.assertIn("alt_text", caught.exception.message_dict)
        ProductImage(product=product, alt_text="Front view").full_clean()

    def test_images_and_layers_come_back_in_order(self):
        """Gallery images sort by `order`, exploded-view layers by `z_order`."""
        product = make_product()
        ProductImage.objects.create(product=product, alt_text="Side", order=2)
        ProductImage.objects.create(product=product, alt_text="Front", order=1)
        ProductLayer.objects.create(product=product, label="keycaps", z_order=5)
        ProductLayer.objects.create(product=product, label="case", z_order=1)
        self.assertEqual([i.alt_text for i in product.images.all()], ["Front", "Side"])
        self.assertEqual([l.label for l in product.layers.all()], ["case", "keycaps"])
