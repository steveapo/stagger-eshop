"""Tests for the dashboard page and the JSON endpoint that feeds it."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.tests.test_models import make_product
from orders.models import Order, OrderItem

User = get_user_model()

KEYS = {
    "totals",
    "revenue_by_day",
    "top_selling",
    "top_rated",
    "top_categories",
    "top_searches",
    "inactive_products",
    "signups_by_day",
}


class StatsApiTests(TestCase):
    """Who may read the statistics, and what odd input does to them."""

    def setUp(self):
        """One account of each role."""
        self.url = reverse("analytics_stats")
        self.admin = User.objects.create_user(
            username="owner", password="pw-for-tests", role=User.Role.ADMIN
        )
        self.staff = User.objects.create_user(
            username="staff", password="pw-for-tests", role=User.Role.PRIVILEGED
        )
        self.customer = User.objects.create_user(username="maria", password="pw-for-tests")

    def place_order(self, days_ago):
        """One order of one Alto 65 (129.90), placed `days_ago` days back."""
        product = make_product(slug=f"alto-{days_ago}")
        order = Order.objects.create(
            total=product.price, shipping_name="T", shipping_address="T"
        )
        Order.objects.filter(pk=order.pk).update(
            created_at=timezone.now() - timedelta(days=days_ago)
        )
        OrderItem.objects.create(
            order=order,
            product=product,
            name_snapshot=product.name,
            price_snapshot=product.price,
            quantity=1,
        )

    def test_urls_match_the_contract(self):
        """The page and its data live under /dashboard/admin/."""
        self.assertEqual(reverse("analytics_dashboard"), "/dashboard/admin/")
        self.assertEqual(self.url, "/dashboard/admin/api/stats/")

    def test_api_requires_admin(self):
        """Anonymous goes to login; every role but administrator gets 403."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url).status_code, 403)

        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_dashboard_page_requires_admin(self):
        """The page follows the same rule as its data."""
        page = reverse("analytics_dashboard")
        self.assertEqual(self.client.get(page).status_code, 302)

        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(page).status_code, 403)

        self.client.force_login(self.admin)
        response = self.client.get(page)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.url)

    def test_api_empty_database_returns_valid_json_with_zeros(self):
        """No data at all still gives every key, with zeros and empty lists."""
        self.client.force_login(self.admin)

        data = self.client.get(self.url).json()

        self.assertEqual(set(data), KEYS)
        self.assertEqual(data["totals"], {"orders": 0, "revenue": "0.00"})
        for key in KEYS - {"totals", "signups_by_day"}:
            self.assertEqual(data[key], [], key)
        # The three accounts made in setUp() joined today.
        today = timezone.localdate().isoformat()
        self.assertEqual(data["signups_by_day"], [{"day": today, "signups": 3}])

    def test_api_returns_money_as_strings_and_dates_as_iso(self):
        """Decimal becomes "129.90" and a date becomes "YYYY-MM-DD"."""
        self.place_order(days_ago=0)
        self.client.force_login(self.admin)

        data = self.client.get(self.url).json()

        today = timezone.localdate().isoformat()
        self.assertEqual(data["totals"], {"orders": 1, "revenue": "129.90"})
        self.assertEqual(data["revenue_by_day"], [{"day": today, "revenue": "129.90"}])
        self.assertEqual(
            data["top_selling"], [{"name": "Alto 65", "units": 1, "revenue": "129.90"}]
        )

    def test_from_and_to_limit_the_period(self):
        """Only orders between the two dates are counted."""
        self.place_order(days_ago=2)
        self.place_order(days_ago=10)
        self.client.force_login(self.admin)
        today = timezone.localdate()

        data = self.client.get(
            self.url,
            {"from": (today - timedelta(days=3)).isoformat(), "to": today.isoformat()},
        ).json()

        self.assertEqual(data["totals"]["orders"], 1)

    def test_category_slug_filters(self):
        """?category=<slug> keeps only that category's sales."""
        self.place_order(days_ago=1)
        self.client.force_login(self.admin)

        data = self.client.get(self.url, {"category": "keyboards"}).json()
        self.assertEqual(data["totals"]["orders"], 1)

    def test_reversed_dates_and_unknown_category_do_not_500(self):
        """from after to is swapped; an unknown slug means all categories."""
        self.place_order(days_ago=2)
        self.client.force_login(self.admin)
        today = timezone.localdate()

        response = self.client.get(
            self.url,
            {
                "from": today.isoformat(),
                "to": (today - timedelta(days=5)).isoformat(),
                "category": "no-such-category",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["totals"]["orders"], 1)

    def test_malformed_dates_fall_back_to_last_30_days(self):
        """Dates that cannot be read are replaced by the default period."""
        self.place_order(days_ago=5)
        self.place_order(days_ago=45)
        self.client.force_login(self.admin)

        for bad in ("abc", "2026-13-40", ""):
            with self.subTest(bad=bad):
                response = self.client.get(self.url, {"from": bad, "to": bad})
                self.assertEqual(response.status_code, 200)
                # Only the order from 5 days ago is inside the last 30 days.
                self.assertEqual(
                    response.json()["totals"],
                    {"orders": 1, "revenue": str(Decimal("129.90"))},
                )
