"""Tests for order history: people see their own orders and nobody else's."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.tests.test_models import make_product
from orders.services import add_to_cart, checkout

User = get_user_model()

SHIPPING = {"shipping_name": "Test Person", "shipping_address": "1 Example Street"}


class OrderOwnershipTests(TestCase):
    """Two users, one order each."""

    def setUp(self):
        """Maria and Nikos each buy one product."""
        self.maria = User.objects.create_user(username="maria", password="pw-for-tests")
        self.nikos = User.objects.create_user(username="nikos", password="pw-for-tests")
        self.product = make_product(stock=5)
        add_to_cart(self.maria, self.product, 1)
        self.marias_order = checkout(self.maria, SHIPPING)
        add_to_cart(self.nikos, self.product, 1)
        self.nikos_order = checkout(self.nikos, SHIPPING)

    def test_anonymous_is_redirected_to_login(self):
        """The history and the order page need a login."""
        detail_url = reverse("order_detail", args=[self.marias_order.pk])
        self.assertEqual(reverse("order_list"), "/orders/")
        self.assertEqual(detail_url, f"/orders/{self.marias_order.pk}/")
        for url in (reverse("order_list"), detail_url):
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_user_can_view_own_order(self):
        """The owner sees the order with its lines."""
        self.client.force_login(self.maria)
        response = self.client.get(reverse("order_detail", args=[self.marias_order.pk]))
        self.assertContains(response, "Alto 65")

    def test_user_cannot_view_other_users_order(self):
        """Somebody else's order number gives 404, as if it did not exist."""
        self.client.force_login(self.maria)
        response = self.client.get(reverse("order_detail", args=[self.nikos_order.pk]))
        self.assertEqual(response.status_code, 404)

    def test_order_history_lists_only_own(self):
        """The list holds the logged-in person's orders and no others."""
        self.client.force_login(self.maria)
        response = self.client.get(reverse("order_list"))
        self.assertEqual(list(response.context["orders"]), [self.marias_order])

    def test_deleting_product_preserves_order_item_snapshot(self):
        """A deleted product leaves the order page readable."""
        self.product.delete()
        line = self.marias_order.items.get()
        self.assertIsNone(line.product)
        self.assertEqual(line.name_snapshot, "Alto 65")
        self.client.force_login(self.maria)
        response = self.client.get(reverse("order_detail", args=[self.marias_order.pk]))
        self.assertContains(response, "Alto 65")
