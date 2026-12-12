"""Tests for /dashboard/ by role: customers keep their own page, staff and
administrators get the shop overview instead."""

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.tests.test_dashboard import give_activity, product
from backoffice.views import UserListView
from engagement.models import ProductView, Rating
from orders.models import Order

User = get_user_model()

# The keys only the customer dashboard has, and only the overview has.
CUSTOMER_KEYS = ("my_ratings", "my_orders", "wishlist", "recommended")
OVERVIEW_KEYS = ("totals", "by_status", "pending_orders", "low_stock", "latest_reviews")


class StaffDashboardTests(TestCase):
    """One account of each role, and a customer with some activity."""

    def setUp(self):
        """A customer who bought, rated and saved a board; a staff member; an admin."""
        self.customer = User.objects.create_user(username="maria", password="pw-for-tests")
        self.staff = User.objects.create_user(
            username="eleni", password="pw-for-tests", role=User.Role.PRIVILEGED
        )
        self.admin = User.objects.create_user(
            username="kostas", password="pw-for-tests", role=User.Role.ADMIN
        )
        self.board = product("Maria board", stock=0)
        self.order = give_activity(self.customer, self.board)
        self.url = reverse("dashboard")

    def get(self, user):
        """Open the dashboard as `user`."""
        self.client.force_login(user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        return response

    def test_customer_keeps_wishlist_and_ratings(self):
        """A customer still sees their own panels and none of the overview."""
        response = self.get(self.customer)
        self.assertContains(response, "Your wishlist")
        self.assertContains(response, "Your ratings")
        self.assertContains(response, "What you looked at, bought, saved and rated")
        for key in OVERVIEW_KEYS:
            self.assertNotIn(key, response.context, key)

    def test_staff_and_admin_get_the_overview(self):
        """No wishlist or ratings, not even in the context; the overview instead."""
        for user in (self.staff, self.admin):
            with self.subTest(user.role):
                response = self.get(user)
                self.assertNotContains(response, "Your wishlist")
                self.assertNotContains(response, "Your ratings")
                self.assertNotContains(response, "bought, saved and rated")
                for key in CUSTOMER_KEYS:
                    self.assertNotIn(key, response.context, key)
                self.assertContains(response, "Sales, last 30 days")
                # The customer's order is in the numbers and the lists.
                self.assertEqual(response.context["totals"]["orders"], 1)
                self.assertEqual(response.context["pending_count"], 1)
                self.assertEqual(response.context["pending_orders"], [self.order])
                self.assertContains(response, f"Order #{self.order.pk}")
                # The sold-out board is flagged and links to its edit page.
                self.assertContains(response, "Out of stock")
                self.assertContains(
                    response, reverse("manage_product_update", args=[self.board.pk])
                )
                self.assertContains(response, reverse("manage_review_list"))

    def test_analytics_link_follows_the_analytics_page_rule(self):
        """Only administrators may open the analytics page, so only they get the link."""
        link = reverse("analytics_dashboard")
        self.assertContains(self.get(self.admin), link)
        self.assertNotContains(self.get(self.staff), link)

    def test_users_panel_follows_the_user_list_rule(self):
        """Each role sees the users panel exactly when the user list lets it in."""
        for user in (self.customer, self.staff, self.admin):
            with self.subTest(user.role):
                allowed = user.role in UserListView.allowed_roles
                self.client.force_login(user)
                list_status = self.client.get(reverse("manage_user_list")).status_code
                self.assertEqual(list_status, 200 if allowed else 403)

                response = self.get(user)
                link = reverse("manage_user_list")
                if allowed:
                    self.assertContains(response, link)
                    self.assertContains(response, "Newest accounts")
                else:
                    self.assertNotContains(response, link)
                    self.assertNotIn("latest_signups", response.context)

    def test_admin_sees_role_counts_and_signups(self):
        """One account per role, the newest first in the sign-ups."""
        response = self.get(self.admin)
        counts = {row["label"]: row["count"] for row in response.context["by_role"]}
        self.assertEqual(
            counts, {"User": 1, "Privileged user": 1, "Administrator": 1}
        )
        self.assertEqual(response.context["latest_signups"][0], self.admin)
        self.assertContains(response, reverse("manage_user_update", args=[self.customer.pk]))

    def test_orders_by_status_counts_every_status(self):
        """Every status has a row, zero included."""
        Order.objects.create(
            user=self.customer,
            total=1,
            shipping_name="Name",
            shipping_address="Street",
            status=Order.Status.CANCELLED,
        )
        counts = {
            row["label"]: row["count"] for row in self.get(self.staff).context["by_status"]
        }
        self.assertEqual(
            counts, {"Pending": 1, "Shipped": 0, "Delivered": 0, "Cancelled": 1}
        )

    def test_staff_and_admin_see_their_own_recent_views(self):
        """Newest first, each product once, with its picture and link."""
        older = product("Older board")
        newer = product("Newer board")
        for user in (self.staff, self.admin):
            with self.subTest(user.role):
                ProductView.objects.create(user=user, product=older)
                ProductView.objects.create(user=user, product=newer)
                ProductView.objects.create(user=user, product=newer)
                response = self.get(user)
                self.assertEqual(response.context["recent_views"], [newer, older])
                self.assertContains(response, "Recently viewed")
                self.assertContains(response, reverse("product_detail", args=[newer.slug]))
                # The thumbnail that pictures.js draws on.
                self.assertContains(response, f'data-product="{newer.slug}"')
                self.assertContains(response, "what you looked at recently")

    def test_staff_do_not_see_another_users_views(self):
        """The customer viewed the board; staff who viewed nothing see none of it."""
        for user in (self.staff, self.admin):
            with self.subTest(user.role):
                response = self.get(user)
                self.assertEqual(response.context["recent_views"], [])
                self.assertNotContains(
                    response, reverse("product_detail", args=[self.board.slug])
                )

    def test_staff_empty_state(self):
        """With no views of their own the panel says so."""
        for user in (self.staff, self.admin):
            with self.subTest(user.role):
                self.assertContains(self.get(user), "You have not viewed any products yet.")

    def test_overview_query_count_is_bounded(self):
        """More orders, reviews and views do not mean more queries."""
        self.client.force_login(self.admin)
        ProductView.objects.create(user=self.admin, product=self.board)
        with CaptureQueriesContext(connection) as first:
            self.client.get(self.url)
        # Counted now: the captured list is read lazily from the connection,
        # which the next request empties.
        queries = len(first)
        for number in range(8):
            other = User.objects.create_user(username=f"buyer{number}", password="pw")
            board = product(f"Board {number}", stock=number)
            give_activity(other, board)
            ProductView.objects.create(user=self.admin, product=board)
        self.assertEqual(Rating.objects.count(), 9)
        self.assertEqual(len(self.client.get(self.url).context["recent_views"]), 8)
        with self.assertNumQueries(queries):
            self.client.get(self.url)


CHART_JS = "cdn.jsdelivr.net/npm/chart.js@4.5.1"


class OverviewChartTests(TestCase):
    """The chart data handed to static/js/overview.js, and who gets which chart."""

    def setUp(self):
        """A customer with one order today; one staff member; one administrator."""
        self.customer = User.objects.create_user(username="maria", password="pw-for-tests")
        self.staff = User.objects.create_user(
            username="eleni", password="pw-for-tests", role=User.Role.PRIVILEGED
        )
        self.admin = User.objects.create_user(
            username="kostas", password="pw-for-tests", role=User.Role.ADMIN
        )
        self.board = product("Maria board")
        give_activity(self.customer, self.board)
        self.url = reverse("dashboard")

    def get(self, user):
        """Open the dashboard as `user`."""
        self.client.force_login(user)
        return self.client.get(self.url)

    def test_revenue_series_covers_every_day_of_the_period(self):
        """31 days (both ends included), zero on quiet days, today's sale last."""
        response = self.get(self.staff)
        data = response.context["chart_data"]
        self.assertEqual(len(data["days"]), 31)
        self.assertEqual(len(data["revenue"]), 31)
        self.assertEqual(data["revenue"][0], "0.00")
        self.assertEqual(data["revenue"][-1], f"{self.board.price:.2f}")
        self.assertEqual(response.context["best_day"]["revenue"], self.board.price)

    def test_status_series_matches_the_list(self):
        """The ring gets one slice per status, in the order of the list."""
        data = self.get(self.staff).context["chart_data"]
        self.assertEqual(
            [(row["key"], row["count"]) for row in data["status"]],
            [("pending", 1), ("shipped", 0), ("delivered", 0), ("cancelled", 0)],
        )

    def test_data_block_and_scripts_are_on_the_page(self):
        """The JSON block, Chart.js and the chart script; no inline script runs."""
        response = self.get(self.staff)
        self.assertContains(response, 'id="overview-data" type="application/json"')
        self.assertContains(response, CHART_JS)
        self.assertContains(response, "js/overview.js")
        self.assertContains(response, 'id="chart-revenue" role="img"')
        self.assertContains(response, 'id="chart-status" role="img"')

    def test_signups_chart_is_for_user_managers_only(self):
        """Only roles the user list lets in get the sign-up numbers."""
        for user in (self.staff, self.admin):
            with self.subTest(user.role):
                response = self.get(user)
                allowed = user.role in UserListView.allowed_roles
                self.assertEqual("signups" in response.context["chart_data"], allowed)
                if allowed:
                    self.assertContains(response, 'id="chart-signups"')
                    self.assertEqual(len(response.context["chart_data"]["signups"]), 31)
                    # Three accounts were made today, in this test.
                    self.assertEqual(response.context["signups_total"], 3)
                else:
                    self.assertNotContains(response, 'id="chart-signups"')
                    self.assertNotContains(response, "Sign-ups")

    def test_customer_page_loads_no_chart(self):
        """The customer dashboard stays as it was: no chart script or data."""
        response = self.get(self.customer)
        self.assertNotContains(response, CHART_JS)
        self.assertNotContains(response, "overview-data")
        self.assertNotIn("chart_data", response.context)

    def test_no_sales_gives_no_best_day(self):
        """With every order cancelled the summary says so instead of a best day."""
        Order.objects.update(status=Order.Status.CANCELLED)
        response = self.get(self.staff)
        self.assertIsNone(response.context["best_day"])
        self.assertContains(response, "No sales in this period.")
