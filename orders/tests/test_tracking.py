"""Tests for the demo delivery map on the order page."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from orders.models import Order
from orders.tracking import DEMO_DELIVERY, delivery_map, route_for, split, stage

User = get_user_model()


def make_order(user, **fields):
    """An order with an address in Athens, unless the fields say otherwise."""
    values = {"user": user, "total": "10.00", "shipping_name": "Maria",
              "shipping_address": "1 Example Street", "shipping_city": "Athens",
              "shipping_country": "GR", **fields}
    return Order.objects.create(**values)


class StageTests(TestCase):
    """Each status puts the truck in its own place on the route."""

    def setUp(self):
        """One user to own the orders."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")

    def test_pending_waits_at_the_warehouse(self):
        """A paid order not shipped yet is "processing", at the start."""
        name, progress, eta = stage(make_order(self.user))
        self.assertEqual((name, progress), ("processing", 0.0))
        self.assertIsNotNone(eta)

    def test_shipped_moves_with_time(self):
        """Half the demo time gone is half the route; the ends are never reached."""
        order = make_order(self.user, status=Order.Status.SHIPPED)
        half = order.created_at + DEMO_DELIVERY / 2
        self.assertEqual(stage(order, half)[:2], ("shipped", 0.5))
        self.assertEqual(stage(order, order.created_at)[1], 0.08)
        self.assertEqual(stage(order, order.created_at + DEMO_DELIVERY * 3)[1], 0.92)

    def test_delivered_is_at_the_door(self):
        """A delivered order is at the end of the route, with no ETA."""
        order = make_order(self.user, status=Order.Status.DELIVERED)
        self.assertEqual(stage(order), ("delivered", 1.0, None))

    def test_cancelled_has_no_map(self):
        """A cancelled order is never delivered, so there is nothing to show."""
        order = make_order(self.user, status=Order.Status.CANCELLED)
        self.assertIsNone(delivery_map(order))


class RouteTests(TestCase):
    """The route comes from the order id: stable, and it varies."""

    def test_same_order_same_route(self):
        """Asking twice gives the same corners."""
        self.assertEqual(route_for(7), route_for(7))

    def test_routes_differ_between_orders(self):
        """Many orders do not all share one route."""
        self.assertGreater(len({tuple(route_for(n)) for n in range(1, 40)}), 3)

    def test_route_runs_along_streets(self):
        """Every leg is straight along x or y, and starts at the warehouse."""
        for n in range(1, 40):
            path = route_for(n)
            self.assertEqual(path[0], (90, 270))
            for a, b in zip(path, path[1:]):
                self.assertTrue(a[0] == b[0] or a[1] == b[1], (n, a, b))

    def test_split_cuts_at_the_right_length(self):
        """Half of a 0 to 100 line is at 50, both parts meet there."""
        done, todo, here = split([(0, 0), (100, 0)], 0.5)
        self.assertEqual(here, (50.0, 0.0))
        self.assertEqual(done[-1], todo[0])
        self.assertEqual(split([(0, 0), (100, 0)], 1)[2], (100, 0))


class OrderPageMapTests(TestCase):
    """The order page shows the map with the right words."""

    def setUp(self):
        """Maria is logged in."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")
        self.client.force_login(self.user)

    def page(self, order):
        """The order page of an order."""
        return self.client.get(reverse("order_detail", args=[order.pk]))

    def test_each_status_on_the_page(self):
        """The stage, the words for screen readers and the demo note are there."""
        cases = [
            (Order.Status.PENDING, "processing", "Being packed at the Stagger warehouse"),
            (Order.Status.SHIPPED, "shipped", "On the road to Athens, Greece"),
            (Order.Status.DELIVERED, "delivered", "Delivered to Athens, Greece"),
        ]
        for status, name, words in cases:
            with self.subTest(status=status):
                response = self.page(make_order(self.user, status=status))
                self.assertContains(response, f'data-stage="{name}"')
                self.assertContains(response, 'role="img"')
                self.assertContains(response, words)
                self.assertContains(response, "Demo tracking, not live")
                self.assertContains(response, "js/ordermap.js")

    def test_shipped_label_says_how_far(self):
        """The label of the picture gives the progress in words."""
        order = make_order(self.user, status=Order.Status.SHIPPED)
        Order.objects.filter(pk=order.pk).update(
            created_at=timezone.now() - DEMO_DELIVERY / 4)
        self.assertContains(self.page(order), "about 25% of the route driven")

    def test_cancelled_order_has_no_map(self):
        """No map and no map script for a cancelled order."""
        response = self.page(make_order(self.user, status=Order.Status.CANCELLED))
        self.assertNotContains(response, "delivery-map")
        self.assertNotContains(response, "js/ordermap.js")

    def test_order_without_city(self):
        """An older order with no city or country still renders."""
        order = make_order(self.user, shipping_city="", shipping_country="")
        response = self.page(order)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ready to go to your address")

    def test_same_route_on_every_visit(self):
        """The route drawn on the page does not change between visits."""
        order = make_order(self.user, status=Order.Status.SHIPPED,
                           created_at=timezone.now() - timedelta(hours=1))
        first = self.page(order).context["delivery"]["route"]
        self.assertEqual(self.page(order).context["delivery"]["route"], first)
