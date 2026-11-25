"""Tests for browsing, searching and filtering the catalogue."""

from decimal import Decimal

from django.http import QueryDict
from django.test import TestCase

from catalog.filters import apply_filters
from catalog.models import Brand, Category, Product


class CatalogueData(TestCase):
    """A small catalogue shared by the test classes below."""

    @classmethod
    def setUpTestData(cls):
        """Two brands, a category with one sub-category, five products."""
        cls.keyforge = Brand.objects.create(name="Keyforge", slug="keyforge")
        cls.basalt = Brand.objects.create(name="Basalt", slug="basalt")
        cls.keyboards = Category.objects.create(name="Keyboards", slug="keyboards")
        cls.kits = Category.objects.create(
            name="DIY Kits", slug="diy-kits", parent=cls.keyboards
        )
        cls.cables = Category.objects.create(name="Cables", slug="cables")

        cls.alto = cls.make("Alto 60", cls.keyforge, cls.keyboards, "89.90", 12,
                            colour="black", layout="60", switch_type="linear")
        cls.meridian = cls.make("Meridian TKL", cls.basalt, cls.keyboards, "149.00", 5,
                                colour="grey", layout="tkl", switch_type="clicky")
        cls.slate = cls.make("Slate 65 Kit", cls.basalt, cls.kits, "139.00", 0,
                             colour="grey", layout="65")
        cls.cable = cls.make("Coiled Cable", cls.basalt, cls.cables, "29.00", 22,
                             colour="black")
        cls.hidden = cls.make("Hidden Board", cls.keyforge, cls.keyboards, "99.00", 3,
                              is_active=False)

    @staticmethod
    def make(name, brand, category, price, stock, **extra):
        """Create one product; the slug is the lower-case name with dashes."""
        return Product.objects.create(
            name=name,
            slug=name.lower().replace(" ", "-"),
            brand=brand,
            category=category,
            price=Decimal(price),
            stock=stock,
            **extra,
        )

    def filtered(self, query_string):
        """Run apply_filters on the active products; return the names found."""
        products = apply_filters(Product.objects.active(), QueryDict(query_string))
        return [product.name for product in products]


class ApplyFiltersTests(CatalogueData):
    """apply_filters on its own, without a page around it."""

    def test_search_matches_name_and_brand(self):
        # "alto" is part of a product name, "basalt" is a brand name.
        self.assertEqual(self.filtered("q=alto"), ["Alto 60"])
        self.assertEqual(
            self.filtered("q=BASALT"), ["Coiled Cable", "Meridian TKL", "Slate 65 Kit"]
        )
        self.assertEqual(self.filtered("q=nothing-like-this"), [])

    def test_filters_combine(self):
        # Every filter narrows the result of the one before it.
        self.assertEqual(self.filtered("colour=grey"), ["Meridian TKL", "Slate 65 Kit"])
        self.assertEqual(self.filtered("colour=grey&in_stock=1"), ["Meridian TKL"])
        self.assertEqual(
            self.filtered(f"brand={self.basalt.pk}&colour=black&q=cable"),
            ["Coiled Cable"],
        )
        self.assertEqual(self.filtered("layout=tkl&switch_type=clicky"), ["Meridian TKL"])
        self.assertEqual(self.filtered("layout=tkl&switch_type=linear"), [])

    def test_price_range_inclusive(self):
        # A product priced exactly at a limit is still inside the range.
        self.assertEqual(
            self.filtered("min_price=89.90&max_price=139.00"),
            ["Alto 60", "Slate 65 Kit"],
        )
        self.assertEqual(self.filtered("max_price=29"), ["Coiled Cable"])
        self.assertEqual(self.filtered("min_price=149"), ["Meridian TKL"])

    def test_sort_by_price_and_newest(self):
        self.assertEqual(
            self.filtered("sort=price"),
            ["Coiled Cable", "Alto 60", "Slate 65 Kit", "Meridian TKL"],
        )
        self.assertEqual(self.filtered("sort=-price")[0], "Meridian TKL")
        # The cable was created last of the visible products.
        self.assertEqual(self.filtered("sort=newest")[0], "Coiled Cable")
        # An unknown sort keeps the default order (by name).
        self.assertEqual(self.filtered("sort=password")[0], "Alto 60")

    def test_invalid_values_are_ignored(self):
        everything = self.filtered("")
        for query_string in [
            "min_price=abc",
            "max_price=-5",
            "min_price=NaN",
            "max_price=1e999",
            "brand=abc",
            "layout=huge",
            "switch_type=squishy",
        ]:
            self.assertEqual(self.filtered(query_string), everything, query_string)
        # Well-formed values that match nothing give an empty result.
        self.assertEqual(self.filtered("min_price=200&max_price=100"), [])
        self.assertEqual(self.filtered("brand=999999"), [])
