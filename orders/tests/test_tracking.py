"""Tests for the demo delivery path on the order page."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from orders.models import Order
from orders.tracking import STEPS, delivery_path

User = get_user_model()
HOUR = timedelta(hours=1)


def make_order(user, **fields):
    """An order with an address in Athens, unless the fields say otherwise."""
    values = {"user": user, "total": "10.00", "shipping_name": "Maria",
              "shipping_address": "1 Example Street", "shipping_city": "Athens",
              "shipping_country": "GR", **fields}
    return Order.objects.create(**values)


def keys(path, state):
    """The keys of the steps in one state."""
    return [step["key"] for step in path["steps"] if step["state"] == state]


class StepTests(TestCase):
    """Each status, with the clock, reaches its own steps."""

    def setUp(self):
        """One user to own the orders."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")

    def at(self, status, after):
        """The path of an order with this status, a while after it was placed."""
        order = make_order(self.user, status=status)
        return delivery_path(order, order.created_at + after)

    def test_pending_moves_through_the_first_steps(self):
        """Placed at once, packing slip after two hours, never past "Packed"."""
        self.assertEqual(self.at(Order.Status.PENDING, timedelta(0))["current"], 0)
        self.assertEqual(keys(self.at(Order.Status.PENDING, 2 * HOUR), "current"), ["slip"])
        late = self.at(Order.Status.PENDING, 100 * HOUR)
        self.assertEqual(keys(late, "current"), ["packed"])
        self.assertEqual(keys(late, "upcoming"), ["courier", "out", "delivered"])

    def test_shipped_covers_the_middle(self):
        """Shipped is with the courier, then out for delivery, never delivered."""
        soon = self.at(Order.Status.SHIPPED, timedelta(minutes=5))
        self.assertEqual(keys(soon, "current"), ["courier"])
        self.assertEqual(len(keys(soon, "done")), 5)
        later = self.at(Order.Status.SHIPPED, 40 * HOUR)
        self.assertEqual(keys(later, "current"), ["out"])
        self.assertEqual(keys(self.at(Order.Status.SHIPPED, 900 * HOUR), "upcoming"), ["delivered"])

    def test_delivered_covers_every_step(self):
        """Every step is done and the last one is current; there is no ETA."""
        path = self.at(Order.Status.DELIVERED, HOUR)
        self.assertEqual(path["current"], len(STEPS) - 1)
        self.assertEqual(keys(path, "upcoming"), [])
        self.assertIsNone(path["eta"])

    def test_cancelled_stops(self):
        """A cancelled order stops where a pending one would be, and says so."""
        path = self.at(Order.Status.CANCELLED, 100 * HOUR)
        self.assertTrue(path["cancelled"])
        self.assertEqual(keys(path, "current"), ["packed"])
        self.assertIsNone(path["eta"])
        self.assertIn("Cancelled", path["summary"])


class TimingTests(TestCase):
    """The demo times: in order, never in the future, the same on every visit."""

    def setUp(self):
        """One user to own the orders."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")

    def times(self, order, now):
        """The times of the steps reached, in order."""
        return [step["time"] for step in delivery_path(order, now)["steps"] if step["time"]]

    def test_times_follow_the_offsets(self):
        """Once enough time has passed, each step is placed time plus its offset."""
        order = make_order(self.user, status=Order.Status.DELIVERED)
        times = self.times(order, order.created_at + 100 * HOUR)
        self.assertEqual(times, [order.created_at + offset for _, _, offset in STEPS])

    def test_times_are_stable(self):
        """Two visits a day apart show the same times."""
        order = make_order(self.user, status=Order.Status.SHIPPED)
        first = self.times(order, order.created_at + 50 * HOUR)
        self.assertEqual(self.times(order, order.created_at + 80 * HOUR), first)

    def test_status_ahead_of_the_clock(self):
        """Shipped ten minutes after placing: the times fit in those ten minutes."""
        order = make_order(self.user, status=Order.Status.SHIPPED)
        now = order.created_at + timedelta(minutes=10)
        times = self.times(order, now)
        self.assertEqual(len(times), 6)
        self.assertEqual(times, sorted(times))
        self.assertEqual(times[-1], now)

    def test_clock_behind_the_order(self):
        """A clock a little behind the order's own time does not break."""
        order = make_order(self.user)
        self.assertEqual(delivery_path(order, order.created_at - HOUR)["current"], 0)


class OrderPagePathTests(TestCase):
    """The order page shows the steps as an ordered list."""

    def setUp(self):
        """Maria is logged in."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")
        self.client.force_login(self.user)

    def page(self, order):
        """The order page of an order."""
        return self.client.get(reverse("order_detail", args=[order.pk]))

    def test_each_status_on_the_page(self):
        """The list, its current step and the words are there; no demo note."""
        cases = [
            (Order.Status.PENDING, "Being prepared at the Stagger warehouse"),
            (Order.Status.SHIPPED, "On the road to Athens, Greece"),
            (Order.Status.DELIVERED, "Delivered to Athens, Greece"),
            (Order.Status.CANCELLED, "Cancelled, the order will not be sent"),
        ]
        for status, words in cases:
            with self.subTest(status=status):
                response = self.page(make_order(self.user, status=status))
                self.assertContains(response, '<ol class="path-steps">')
                self.assertContains(response, 'aria-current="step"', count=1)
                self.assertContains(response, 'class="path-art" aria-hidden="true"')
                self.assertContains(response, words)
                self.assertNotContains(response, "Demo tracking, not live")
                self.assertContains(response, "js/orderpath.js")
                for _, label, _ in STEPS:
                    self.assertContains(response, label)

    def test_cancelled_is_marked(self):
        """A cancelled order has the stopped class and the "Cancelled" tag."""
        response = self.page(make_order(self.user, status=Order.Status.CANCELLED))
        self.assertContains(response, "path is-cancelled")
        self.assertContains(response, '<span class="path-stop">Cancelled</span>')

    def test_order_without_city(self):
        """An older order with no city or country still renders."""
        order = make_order(self.user, status=Order.Status.SHIPPED,
                           shipping_city="", shipping_country="")
        self.assertContains(self.page(order), "On the road to your address")
