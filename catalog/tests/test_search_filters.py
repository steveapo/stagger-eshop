"""Tests for browsing, searching and filtering the catalogue."""

from decimal import Decimal

from django.http import QueryDict
from django.test import TestCase
from django.urls import reverse

from catalog.filters import apply_filters
from catalog.models import Brand, Category, Product, ProductImage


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


class ProductListPageTests(CatalogueData):
    """The list pages, asked for the way a browser would."""

    def get(self, url, params=None):
        """GET a page over HTTPS (plain HTTP is redirected when DEBUG is off)."""
        return self.client.get(url, params, secure=True)

    def test_list_shows_products_with_filter_form(self):
        response = self.get(reverse("product_list"))
        self.assertTemplateUsed(response, "catalog/product_list.html")
        self.assertContains(response, "Alto 60")
        self.assertContains(response, "<h1", count=1)
        # Every form control has a label pointing at it.
        for field in ["q", "brand", "min_price", "max_price", "colour",
                      "layout", "switch_type", "in_stock", "sort"]:
            self.assertContains(response, f'for="id_{field}"')
            self.assertContains(response, f'id="id_{field}"')

    def test_price_fields_step_by_euro_but_accept_cents(self):
        # stepper.js moves data-stepper="price" fields by whole euros;
        # step="0.01" stays so a typed 0.12 is still valid.
        response = self.get(reverse("product_list"), {"min_price": "0.12"})
        for field in ["min_price", "max_price"]:
            self.assertContains(
                response,
                f'name="{field}" min="0" step="0.01" data-stepper="price"',
            )
        self.assertContains(response, 'value="0.12"')
        self.assertContains(response, "js/stepper.js")

    def test_product_without_image_shows_placeholder_with_alt_text(self):
        response = self.get(reverse("product_list"), {"q": "alto"})
        self.assertContains(response, "img/placeholder-iso.svg")
        self.assertContains(response, 'alt="Alto 60')

    def test_category_includes_subcategories(self):
        # A top-level category also shows what its sub-categories hold.
        response = self.get(reverse("category", args=["keyboards"]))
        self.assertContains(response, "Alto 60")
        self.assertContains(response, "Slate 65 Kit")
        self.assertNotContains(response, "Coiled Cable")
        # A sub-category shows only its own products.
        response = self.get(reverse("category", args=["diy-kits"]))
        self.assertContains(response, "Slate 65 Kit")
        self.assertNotContains(response, "Alto 60")
        # The breadcrumb leads back up to the parent category.
        self.assertContains(response, reverse("category", args=["keyboards"]))
        # Filters work inside a category as well.
        response = self.get(reverse("category", args=["keyboards"]), {"colour": "black"})
        self.assertContains(response, "Alto 60")
        self.assertNotContains(response, "Slate 65 Kit")

    def test_unknown_category_is_404(self):
        response = self.get(reverse("category", args=["no-such-category"]))
        self.assertEqual(response.status_code, 404)

    def test_inactive_products_hidden(self):
        response = self.get(reverse("product_list"))
        self.assertNotContains(response, "Hidden Board")
        response = self.get(reverse("product_list"), {"q": "hidden"})
        self.assertNotContains(response, "Hidden Board")
        response = self.get(reverse("category", args=["keyboards"]))
        self.assertNotContains(response, "Hidden Board")
        # Its own page answers "not found", as if it did not exist.
        response = self.get(reverse("product_detail", args=[self.hidden.slug]))
        self.assertEqual(response.status_code, 404)

    def test_card_links_to_the_product_page(self):
        response = self.get(reverse("product_list"), {"q": "alto"})
        self.assertContains(response, reverse("product_detail", args=["alto-60"]))

    def test_card_shows_stars_and_bare_count(self):
        from django.contrib.auth import get_user_model
        from engagement.models import Rating

        user = get_user_model().objects.create_user("ada", password="pw")
        Rating.objects.create(user=user, product=self.alto, stars=Decimal("3.5"))
        response = self.get(reverse("product_list"), {"q": "alto"})
        self.assertContains(response, 'data-halves="7"')
        self.assertContains(response, 'class="card-rating-count" aria-hidden="true">1<')
        self.assertContains(response, "3.5 out of 5, 1 rating<")
        self.assertNotContains(response, "from 1 rating")

    def test_card_without_ratings_shows_empty_stars_and_no_count(self):
        response = self.get(reverse("product_list"), {"q": "meridian"})
        self.assertContains(response, 'data-halves="0"')
        self.assertNotContains(response, "card-rating-count")
        self.assertContains(response, "No ratings yet")

    def test_card_button_keeps_its_name_and_out_of_stock_reads(self):
        response = self.get(reverse("product_list"))
        self.assertContains(response, 'aria-label="Add Alto 60 to cart"')
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertContains(response, "Out of stock")  # Slate 65 Kit has none

    def test_detail_page_shows_product_and_breadcrumbs(self):
        response = self.get(reverse("product_detail", args=[self.slate.slug]))
        self.assertTemplateUsed(response, "catalog/product_detail.html")
        self.assertContains(response, "<h1", count=1)
        self.assertContains(response, "Slate 65 Kit")
        self.assertContains(response, "139.00")
        self.assertContains(response, "Out of stock")
        # Breadcrumbs: parent category, then the product's own category.
        self.assertContains(response, reverse("category", args=["keyboards"]))
        self.assertContains(response, reverse("category", args=["diy-kits"]))
        # No picture was uploaded, so the placeholder stands in, with alt text.
        self.assertContains(response, "img/placeholder-iso.svg")
        self.assertContains(response, 'alt="Slate 65 Kit')

    def test_detail_page_shows_gallery_alt_text(self):
        ProductImage.objects.create(
            product=self.alto, image="products/gallery/alto.jpg",
            alt_text="Alto 60 seen from the side",
        )
        response = self.get(reverse("product_detail", args=[self.alto.slug]))
        self.assertContains(response, 'alt="Alto 60 seen from the side"')
        # Only the product's own pictures: the suggestion cards further down
        # may still show their placeholder.
        media = response.content.decode().split('class="product-media"')[1]
        media = media.split('id="lightbox"')[0]
        self.assertNotIn("img/placeholder-iso.svg", media)

    def test_unknown_product_is_404(self):
        response = self.get(reverse("product_detail", args=["no-such-product"]))
        self.assertEqual(response.status_code, 404)

    def test_pagination_keeps_filters(self):
        for number in range(13):
            self.make(f"Red Cable {number:02}", self.basalt, self.cables, "9.00", 1,
                      colour="red")
        response = self.get(reverse("product_list"), {"colour": "red"})
        self.assertEqual(len(response.context["products"]), 12)
        self.assertNotContains(response, "Red Cable 12")
        # The link to page 2 carries the filter along (& is written &amp; in HTML).
        self.assertContains(response, "?colour=red&amp;page=2")
        response = self.get(reverse("product_list"), {"colour": "red", "page": "2"})
        self.assertContains(response, "Red Cable 12")
        self.assertContains(response, "?colour=red&amp;page=1")

    def test_hostile_search_text_is_escaped_and_safe(self):
        script = "<script>alert(1)</script>"
        for text in ["'; DROP TABLE--", script, "x" * 10_000]:
            response = self.get(reverse("product_list"), {"q": text})
            self.assertEqual(response.status_code, 200)
            # The text may be shown back, but never as working HTML.
            self.assertNotContains(response, script)
        response = self.get(reverse("product_list"), {"q": script})
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
        # The table is still there and still holds the products.
        self.assertEqual(Product.objects.count(), 5)

    def test_bad_filter_values_never_500(self):
        bad_queries = [
            {"min_price": "abc"},
            {"min_price": "200", "max_price": "100"},
            {"min_price": "-10", "max_price": "-1"},
            {"brand": "999999"},
            {"brand": "abc"},
            {"brand": "9" * 40},
            {"max_price": "NaN"},
            {"min_price": "1e999"},
            {"layout": "huge", "switch_type": "squishy", "sort": "password"},
            {"in_stock": "maybe", "colour": "%_'\""},
        ]
        for params in bad_queries:
            response = self.get(reverse("product_list"), params)
            self.assertEqual(response.status_code, 200, params)
        # A page that does not exist is "not found", not a server error.
        response = self.get(reverse("product_list"), {"page": "abc"})
        self.assertEqual(response.status_code, 404)
        response = self.get(reverse("product_list"), {"page": "9999"})
        self.assertEqual(response.status_code, 404)
