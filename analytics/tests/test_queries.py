"""Tests for the statistics queries behind the administrator dashboard."""

from datetime import date, datetime, timezone
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from analytics import queries
from catalog.models import Category
from catalog.tests.test_models import make_product
from engagement.models import ProductView, Rating, SearchLog
from orders.models import Order, OrderItem

User = get_user_model()

# The period most tests ask about.
START = date(2026, 3, 1)
END = date(2026, 3, 31)


def at(day, hour=12):
    """A moment on the given day of March 2026, in UTC."""
    return datetime(2026, 3, day, hour, tzinfo=timezone.utc)


def make_order(when, lines, status=Order.Status.PENDING):
    """Create an order placed at `when` from (product, quantity) pairs.

    created_at is auto_now_add, so create() always stores "now"; update()
    is the way to move the order to another date for a test.
    """
    order = Order.objects.create(
        total=Decimal("0.00"), status=status, shipping_name="T", shipping_address="T"
    )
    Order.objects.filter(pk=order.pk).update(created_at=when)
    for product, quantity in lines:
        OrderItem.objects.create(
            order=order,
            product=product,
            name_snapshot=product.name,
            price_snapshot=product.price,
            quantity=quantity,
        )
    return order


class QueryTests(TestCase):
    """Each query counts the right rows for a period and a category."""

    def setUp(self):
        """Two categories (one with a sub-category) and three products."""
        self.keyboards = Category.objects.create(name="Keyboards", slug="keyboards")
        self.kits = Category.objects.create(name="Kits", slug="kits", parent=self.keyboards)
        self.keycaps = Category.objects.create(name="Keycaps", slug="keycaps")
        self.board = make_product(category=self.keyboards)  # 129.90
        self.kit = make_product(
            name="Bare Kit", slug="bare-kit", price=Decimal("80.00"), category=self.kits
        )
        self.caps = make_product(
            name="Dune Keycaps", slug="dune-keycaps", price=Decimal("39.50"),
            category=self.keycaps,
        )

    def test_totals_and_revenue(self):
        """Orders are counted once; revenue is price x quantity per line."""
        make_order(at(5), [(self.board, 2), (self.caps, 1)])
        make_order(at(5), [(self.caps, 2)])
        make_order(at(9), [(self.kit, 1)])

        self.assertEqual(
            queries.totals(START, END, None),
            {"orders": 3, "revenue": Decimal("458.30")},
        )
        self.assertEqual(
            queries.revenue_by_day(START, END, None),
            [
                {"day": date(2026, 3, 5), "revenue": Decimal("378.30")},
                {"day": date(2026, 3, 9), "revenue": Decimal("80.00")},
            ],
        )

    def test_totals_with_no_orders_are_zero(self):
        """An empty period gives 0 and 0.00, never None."""
        self.assertEqual(
            queries.totals(START, END, None), {"orders": 0, "revenue": Decimal("0.00")}
        )

    def test_top_selling_orders_by_quantity(self):
        """The product with the most units sold comes first."""
        make_order(at(5), [(self.board, 1), (self.caps, 3)])
        make_order(at(6), [(self.caps, 2), (self.kit, 2)])

        rows = queries.top_selling(START, END, None)

        self.assertEqual(
            [(row["name"], row["units"]) for row in rows],
            [("Dune Keycaps", 5), ("Bare Kit", 2), ("Alto 65", 1)],
        )
        self.assertEqual(rows[0]["revenue"], Decimal("197.50"))

    def test_category_filter_applies(self):
        """Only lines, ratings and views of the chosen category are counted."""
        make_order(at(5), [(self.board, 1), (self.caps, 3)])
        user = User.objects.create_user(username="maria", password="pw-for-tests")
        Rating.objects.create(user=user, product=self.board, stars=4)
        Rating.objects.create(user=user, product=self.caps, stars=5)
        Rating.objects.update(created_at=at(5))
        ProductView.objects.create(product=self.board)
        ProductView.objects.create(product=self.caps)
        ProductView.objects.update(viewed_at=at(5))

        self.assertEqual(
            queries.totals(START, END, self.keycaps),
            {"orders": 1, "revenue": Decimal("118.50")},
        )
        self.assertEqual(
            [row["name"] for row in queries.top_selling(START, END, self.keycaps)],
            ["Dune Keycaps"],
        )
        self.assertEqual(
            [row["name"] for row in queries.top_rated(START, END, self.keycaps)],
            ["Dune Keycaps"],
        )
        self.assertEqual(
            queries.top_viewed_categories(START, END, self.keycaps),
            [{"name": "Keycaps", "views": 1}],
        )
        inactive = queries.unviewed_or_unsold_products(START, END, self.keycaps)
        self.assertEqual(inactive, [])

    def test_category_filter_includes_sub_categories(self):
        """Choosing Keyboards also counts products filed under Kits."""
        make_order(at(5), [(self.board, 1), (self.kit, 1), (self.caps, 1)])

        self.assertEqual(
            queries.totals(START, END, self.keyboards),
            {"orders": 1, "revenue": Decimal("209.90")},
        )
        self.assertEqual(
            {row["name"] for row in queries.top_selling(START, END, self.keyboards)},
            {"Alto 65", "Bare Kit"},
        )

    def test_date_range_filter_applies(self):
        """Rows outside the period are ignored by every query."""
        make_order(datetime(2026, 2, 28, 12, tzinfo=timezone.utc), [(self.board, 1)])
        make_order(at(10), [(self.caps, 1)])
        make_order(datetime(2026, 4, 1, 0, 30, tzinfo=timezone.utc), [(self.kit, 1)])
        SearchLog.objects.create(term="old", result_count=1)
        SearchLog.objects.update(created_at=datetime(2026, 2, 1, tzinfo=timezone.utc))
        new_user = User.objects.create_user(username="old", password="pw-for-tests")
        User.objects.filter(pk=new_user.pk).update(
            date_joined=datetime(2026, 1, 1, tzinfo=timezone.utc)
        )

        self.assertEqual(
            queries.totals(START, END, None), {"orders": 1, "revenue": Decimal("39.50")}
        )
        self.assertEqual(
            [row["name"] for row in queries.top_selling(START, END, None)],
            ["Dune Keycaps"],
        )
        self.assertEqual(queries.top_searches(START, END, None), [])
        self.assertEqual(queries.signups_by_day(START, END, None), [])

    def test_end_date_is_inclusive(self):
        """An order placed late on the last day still belongs to the period."""
        make_order(at(31, hour=23), [(self.board, 1)])

        self.assertEqual(queries.totals(START, END, None)["orders"], 1)
        self.assertEqual(
            queries.revenue_by_day(END, END, None),
            [{"day": END, "revenue": Decimal("129.90")}],
        )

    def test_cancelled_orders_are_left_out(self):
        """A cancelled order brings no revenue and no sales."""
        make_order(at(5), [(self.board, 2)], status=Order.Status.CANCELLED)
        make_order(at(5), [(self.caps, 1)], status=Order.Status.DELIVERED)

        self.assertEqual(
            queries.totals(START, END, None), {"orders": 1, "revenue": Decimal("39.50")}
        )
        self.assertEqual(
            [row["name"] for row in queries.top_selling(START, END, None)],
            ["Dune Keycaps"],
        )
        unsold = {
            row["name"]: row["sold"]
            for row in queries.unviewed_or_unsold_products(START, END, None)
        }
        self.assertFalse(unsold["Alto 65"])

    def test_deleted_product_still_counts_by_snapshot(self):
        """Deleting a product empties OrderItem.product but keeps the sale."""
        make_order(at(5), [(self.caps, 2)])
        self.caps.delete()

        self.assertEqual(
            queries.totals(START, END, None), {"orders": 1, "revenue": Decimal("79.00")}
        )
        self.assertEqual(
            queries.top_selling(START, END, None),
            [{"name": "Dune Keycaps", "units": 2, "revenue": Decimal("79.00")}],
        )

    def test_top_rated_orders_by_average(self):
        """Best average first; more ratings wins a tie."""
        maria = User.objects.create_user(username="maria", password="pw-for-tests")
        nikos = User.objects.create_user(username="nikos", password="pw-for-tests")
        Rating.objects.create(user=maria, product=self.board, stars=5)
        Rating.objects.create(user=nikos, product=self.board, stars=5)
        Rating.objects.create(user=maria, product=self.kit, stars=5)
        Rating.objects.create(user=maria, product=self.caps, stars=2)
        Rating.objects.update(created_at=at(5))

        rows = queries.top_rated(START, END, None)

        self.assertEqual(
            [(row["name"], row["average"], row["ratings"]) for row in rows],
            [("Alto 65", 5.0, 2), ("Bare Kit", 5.0, 1), ("Dune Keycaps", 2.0, 1)],
        )
        # A float, not a Decimal: the dashboard's JSON would turn a Decimal
        # into the text "5.0", and the chart needs a number.
        self.assertIsInstance(rows[0]["average"], float)

    def test_views_searches_and_signups_are_counted(self):
        """Views group by category, searches by term, signups by day."""
        for product in (self.board, self.board, self.caps):
            ProductView.objects.create(product=product)
        ProductView.objects.update(viewed_at=at(5))
        for term in ("Linear", "linear", "keycaps"):
            SearchLog.objects.create(term=term, result_count=3)
        SearchLog.objects.update(created_at=at(5))
        User.objects.create_user(username="maria", password="pw-for-tests")
        User.objects.create_user(username="nikos", password="pw-for-tests")
        User.objects.update(date_joined=at(7))

        self.assertEqual(
            queries.top_viewed_categories(START, END, None),
            [{"name": "Keyboards", "views": 2}, {"name": "Keycaps", "views": 1}],
        )
        # "Linear" and "linear" are the same search.
        self.assertEqual(
            queries.top_searches(START, END, None),
            [{"query": "linear", "searches": 2}, {"query": "keycaps", "searches": 1}],
        )
        self.assertEqual(
            queries.signups_by_day(START, END, None),
            [{"day": date(2026, 3, 7), "signups": 2}],
        )

    def test_unviewed_or_unsold_products(self):
        """A product is listed when it lacks a view or a sale in the period."""
        make_order(at(5), [(self.board, 1), (self.kit, 1)])
        ProductView.objects.create(product=self.board)
        ProductView.objects.create(product=self.caps)
        ProductView.objects.update(viewed_at=at(5))

        self.assertEqual(
            queries.unviewed_or_unsold_products(START, END, None),
            [
                {"name": "Bare Kit", "slug": "bare-kit", "viewed": False, "sold": True},
                {"name": "Dune Keycaps", "slug": "dune-keycaps", "viewed": True, "sold": False},
            ],
        )

    def test_lists_are_capped_at_ten(self):
        """No list grows past ten rows however much data there is."""
        for number in range(12):
            product = make_product(name=f"Board {number}", slug=f"board-{number}")
            make_order(at(5), [(product, 1)])

        self.assertEqual(len(queries.top_selling(START, END, None)), 10)
        self.assertEqual(len(queries.unviewed_or_unsold_products(START, END, None)), 10)

    def test_queries_use_aggregation(self):
        """Each function is one SQL query however many rows there are.

        A loop that asked the database once per order or product would need
        more queries as the data grows; one query proves the database does
        the counting.
        """
        user = User.objects.create_user(username="maria", password="pw-for-tests")
        for day in (3, 4, 5, 6):
            make_order(at(day), [(self.board, 1), (self.caps, 2), (self.kit, 1)])
            ProductView.objects.create(product=self.board)
            SearchLog.objects.create(term=f"term {day}", result_count=1)
        Rating.objects.create(user=user, product=self.board, stars=4)

        functions = [
            queries.totals,
            queries.revenue_by_day,
            queries.top_selling,
            queries.top_rated,
            queries.top_viewed_categories,
            queries.top_searches,
            queries.unviewed_or_unsold_products,
            queries.signups_by_day,
        ]
        for function in functions:
            with self.subTest(function=function.__name__):
                with self.assertNumQueries(1):
                    function(START, END, self.keyboards)
