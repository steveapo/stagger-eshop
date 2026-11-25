"""Tests for logging product views and searches, and the "popular" sort."""

from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.http import QueryDict
from django.test import TestCase
from django.urls import reverse

from catalog.filters import apply_filters
from catalog.models import Brand, Category, Product
from engagement.models import ProductView, Rating, SearchLog

User = get_user_model()


class LoggingData(TestCase):
    """One user and two products shared by the test classes below."""

    @classmethod
    def setUpTestData(cls):
        """Create the user and products once for the whole class."""
        cls.user = User.objects.create_user("maria", password="test-pass-123")
        brand = Brand.objects.create(name="Keyforge", slug="keyforge")
        category = Category.objects.create(name="Keyboards", slug="keyboards")
        cls.alto = Product.objects.create(
            name="Alto 60", slug="alto-60", brand=brand, category=category,
            price=Decimal("89.90"), stock=5,
        )
        cls.meridian = Product.objects.create(
            name="Meridian TKL", slug="meridian-tkl", brand=brand, category=category,
            price=Decimal("149.00"), stock=5,
        )


class ViewLoggingTests(LoggingData):
    """Opening a product page stores one ProductView row."""

    def test_product_view_logged(self):
        url = reverse("product_detail", args=[self.alto.slug])

        # Anonymous visitor: no user, but the session key tells visitors apart.
        self.client.get(url)
        view = ProductView.objects.get()
        self.assertEqual(view.product, self.alto)
        self.assertIsNone(view.user)
        self.assertEqual(view.session_key, self.client.session.session_key)
        self.assertTrue(view.session_key)

        # Logged-in visitor: the user is stored.
        self.client.force_login(self.user)
        self.client.get(url)
        self.assertEqual(ProductView.objects.count(), 2)
        self.assertTrue(
            ProductView.objects.filter(user=self.user, product=self.alto).exists()
        )

    def test_missing_product_logs_nothing(self):
        response = self.client.get(reverse("product_detail", args=["no-such-product"]))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(ProductView.objects.count(), 0)

    def test_failed_logging_does_not_break_the_page(self):
        url = reverse("product_detail", args=[self.alto.slug])
        with mock.patch.object(
            ProductView.objects, "create", side_effect=DatabaseError("boom")
        ):
            # assertLogs also keeps the expected error out of the test output.
            with self.assertLogs("engagement.services", level="ERROR"):
                response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

        with mock.patch.object(
            SearchLog.objects, "create", side_effect=DatabaseError("boom")
        ):
            with self.assertLogs("engagement.services", level="ERROR"):
                response = self.client.get(reverse("product_list"), {"q": "alto"})
        self.assertEqual(response.status_code, 200)


class SearchLoggingTests(LoggingData):
    """A search on the product list stores one SearchLog row."""

    def test_search_logged_and_blank_skipped(self):
        url = reverse("product_list")

        self.client.get(url, {"q": "  alto "})
        log = SearchLog.objects.get()
        self.assertEqual(log.term, "alto")
        self.assertEqual(log.result_count, 1)
        self.assertIsNone(log.user)

        # No search text, or only spaces: nothing to log.
        self.client.get(url)
        self.client.get(url, {"q": "   "})
        self.assertEqual(SearchLog.objects.count(), 1)

        # A search that finds nothing is logged with zero results.
        self.client.force_login(self.user)
        self.client.get(url, {"q": "zzz"})
        log = SearchLog.objects.get(term="zzz")
        self.assertEqual(log.result_count, 0)
        self.assertEqual(log.user, self.user)

    def test_long_term_truncated(self):
        self.client.get(reverse("product_list"), {"q": "k" * 150})
        self.assertEqual(SearchLog.objects.get().term, "k" * 100)

    def test_other_pages_of_a_search_not_logged_again(self):
        self.client.get(reverse("product_list"), {"q": "alto", "page": "2"})
        self.assertEqual(SearchLog.objects.count(), 0)


class PopularSortTests(LoggingData):
    """sort=popular in apply_filters."""

    def test_popular_sort_keeps_rating_numbers_correct(self):
        other = User.objects.create_user("nikos", password="test-pass-123")
        # Alto: 1 view, ratings 5 and 5. Meridian: 3 views, ratings 2 and 4.
        ProductView.objects.create(product=self.alto)
        for _ in range(3):
            ProductView.objects.create(product=self.meridian)
        Rating.objects.create(user=self.user, product=self.alto, stars=5)
        Rating.objects.create(user=other, product=self.alto, stars=5)
        Rating.objects.create(user=self.user, product=self.meridian, stars=2)
        Rating.objects.create(user=other, product=self.meridian, stars=4)

        products = list(
            apply_filters(
                Product.objects.active().with_rating(), QueryDict("sort=popular")
            )
        )
        self.assertEqual([p.name for p in products], ["Meridian TKL", "Alto 60"])
        # 2 ratings each, not 2 ratings x 3 views = 6.
        self.assertEqual([p.rating_count for p in products], [2, 2])
        self.assertEqual([p.avg_rating for p in products], [3.0, 5.0])

        # The rating filter and the popular sort work together too.
        products = apply_filters(
            Product.objects.active(), QueryDict("sort=popular&min_rating=4")
        )
        self.assertEqual([p.name for p in products], ["Alto 60"])

    def test_products_without_views_come_last(self):
        ProductView.objects.create(product=self.meridian)
        products = apply_filters(Product.objects.active(), QueryDict("sort=popular"))
        self.assertEqual([p.name for p in products], ["Meridian TKL", "Alto 60"])
