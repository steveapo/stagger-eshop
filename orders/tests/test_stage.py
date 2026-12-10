"""The status chip of an order always names the step its delivery path is at.

tracking.stage is the one place the chip's words come from. These tests go
through every stage, on the path itself and on every page that shows the
chip, so a chip that disagrees with the path fails here.
"""

import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from orders.models import Order
from orders.tracking import STEPS, delivery_path, stage

from .test_tracking import make_order

User = get_user_model()
HOUR = timedelta(hours=1)

# (status, time since the order was placed, the words on the chip).
# Each time sits well inside its step, so a test that takes a second
# longer still lands on the same one. Together they reach every step.
CASES = [
    (Order.Status.PENDING, timedelta(seconds=20), "Order placed"),
    (Order.Status.PENDING, timedelta(minutes=30), "Payment confirmed"),
    (Order.Status.PENDING, 1.5 * HOUR, "Fulfilment started"),
    (Order.Status.PENDING, 3 * HOUR, "Packing slip printed"),
    (Order.Status.PENDING, 10 * HOUR, "Packed"),
    (Order.Status.SHIPPED, 10 * HOUR, "Handed to courier"),
    (Order.Status.SHIPPED, 40 * HOUR, "Out for delivery"),
    (Order.Status.DELIVERED, 50 * HOUR, "Delivered"),
    (Order.Status.CANCELLED, 3 * HOUR, "Cancelled"),
]

CHIP = re.compile(r'<dt>Status</dt><dd><span class="tag">([^<]*)</span>')
CURRENT = re.compile(
    r'aria-current="step">\s*<span class="path-node" aria-hidden="true"></span>\s*'
    r'<span class="path-label">([^<]*)</span>(?:.*?<span class="path-stop">([^<]*)</span>)?',
    re.S,
)


def placed(user, status, ago):
    """An order with this status, placed this long ago."""
    order = make_order(user, status=status)
    Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - ago)
    return Order.objects.get(pk=order.pk)


class StageTests(TestCase):
    """stage() and the path agree at every moment, for every status."""

    def setUp(self):
        """One user to own the orders."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")

    def test_every_step_is_reached(self):
        """The cases above cover all eight steps and the cancelled stop."""
        labels = {label for _, _, label in CASES}
        self.assertEqual(labels, {label for _, label, _ in STEPS} | {"Cancelled"})

    def test_stage_matches_the_path(self):
        """Half-hourly over three days, the chip names the path's current step."""
        for status in Order.Status:
            order = make_order(self.user, status=status)
            for half_hours in range(0, 6 * 24):
                now = order.created_at + half_hours * HOUR / 2
                with self.subTest(status=status, at=now - order.created_at):
                    path = delivery_path(order, now)
                    current = [s for s in path["steps"] if s["state"] == "current"]
                    self.assertEqual(len(current), 1)
                    expected = "Cancelled" if path["cancelled"] else current[0]["label"]
                    self.assertEqual(stage(order, now)["label"], expected)
                    self.assertEqual(path["stage"]["label"], expected)

    def test_each_case(self):
        """Each case's status and time give its words."""
        for status, ago, label in CASES:
            with self.subTest(status=status, ago=ago):
                self.assertEqual(placed(self.user, status, ago).stage["label"], label)


class ChipOnPagesTests(TestCase):
    """Every page that shows an order's status shows the stage."""

    def setUp(self):
        """Maria is logged in."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")
        self.client.force_login(self.user)

    def test_order_page_chip_matches_the_path(self):
        """The summary's chip and the path's current step say the same."""
        for status, ago, label in CASES:
            with self.subTest(label=label):
                order = placed(self.user, status, ago)
                html = self.client.get(reverse("order_detail", args=[order.pk])).content.decode()
                chip = CHIP.search(html).group(1)
                step, stop = CURRENT.search(html).groups()
                self.assertEqual(chip, label)
                self.assertEqual(chip, stop or step)

    def test_order_list_and_dashboard_show_the_stage(self):
        """The list of orders and the dashboard use the same words."""
        for status, ago, label in CASES:
            with self.subTest(label=label):
                Order.objects.all().delete()
                placed(self.user, status, ago)
                orders = self.client.get(reverse("order_list"))
                self.assertContains(orders, f'<span class="tag">{label}</span>', html=False)
                dashboard = self.client.get(reverse("dashboard"))
                self.assertContains(dashboard, f"&middot; {label} &middot;", html=False)
