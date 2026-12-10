"""Tests for changing the address of an order and cancelling it."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.tests.test_models import make_product
from orders.models import Order
from orders.services import OrderLockedError, add_to_cart, cancel_order, checkout

User = get_user_model()

SHIPPING = {"shipping_name": "Test Person", "shipping_address": "1 Example Street"}

NEW_ADDRESS = {
    "shipping_name": "Maria Papadopoulou",
    "shipping_line1": "12 Ermou Street",
    "shipping_line2": "",
    "shipping_city": "Athens",
    "shipping_postcode": "10563",
    "shipping_country": "GR",
    "shipping_phone": "210 123 4567",
}


class EditCancelTests(TestCase):
    """Maria has a pending order of 2 keyboards; Nikos has none of his own here."""

    def setUp(self):
        """Stock starts at 5; Maria's order takes 2."""
        self.maria = User.objects.create_user(username="maria", password="pw-for-tests")
        self.nikos = User.objects.create_user(username="nikos", password="pw-for-tests")
        self.product = make_product(stock=5)
        add_to_cart(self.maria, self.product, 2)
        self.order = checkout(self.maria, SHIPPING)
        self.edit_url = reverse("order_edit", args=[self.order.pk])
        self.cancel_url = reverse("order_cancel", args=[self.order.pk])
        self.detail_url = reverse("order_detail", args=[self.order.pk])

    def test_anonymous_is_sent_to_login(self):
        """Both pages need a login."""
        for url in (self.edit_url, self.cancel_url):
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_other_users_order_is_404(self):
        """Nobody else can see, change or cancel the order."""
        self.client.force_login(self.nikos)
        for url in (self.edit_url, self.cancel_url):
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.post(url, NEW_ADDRESS).status_code, 404)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_detail_links_only_while_pending(self):
        """The order page offers both actions only for a pending order."""
        self.client.force_login(self.maria)
        response = self.client.get(self.detail_url)
        self.assertContains(response, self.edit_url)
        self.assertContains(response, self.cancel_url)
        Order.objects.filter(pk=self.order.pk).update(status=Order.Status.SHIPPED)
        response = self.client.get(self.detail_url)
        self.assertNotContains(response, self.edit_url)
        self.assertNotContains(response, self.cancel_url)

    def test_edit_changes_address(self):
        """A valid address is saved in parts and joined, phone made international."""
        self.client.force_login(self.maria)
        self.assertEqual(self.client.get(self.edit_url).status_code, 200)
        response = self.client.post(self.edit_url, NEW_ADDRESS)
        self.assertRedirects(response, self.detail_url)
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipping_city, "Athens")
        self.assertEqual(self.order.shipping_phone, "+30 2101234567")
        self.assertEqual(self.order.shipping_address, "12 Ermou Street\n10563 Athens\nGreece")

    def test_edit_invalid_shows_errors(self):
        """A missing city keeps the page with an error and changes nothing."""
        self.client.force_login(self.maria)
        response = self.client.post(self.edit_url, {**NEW_ADDRESS, "shipping_city": ""})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipping_address, "1 Example Street")

    def test_cancel_get_changes_nothing(self):
        """Opening the page only asks."""
        self.client.force_login(self.maria)
        self.assertContains(self.client.get(self.cancel_url), "Yes, cancel the order")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_cancel_post_cancels_and_restocks(self):
        """The button cancels the order and puts the 2 keyboards back."""
        self.client.force_login(self.maria)
        self.assertRedirects(self.client.post(self.cancel_url), self.detail_url)
        self.order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELLED)
        self.assertEqual(self.product.stock, 5)

    def test_cannot_cancel_twice(self):
        """A second cancel neither restocks again nor errors: it goes back to the order."""
        cancel_order(self.order)
        with self.assertRaises(OrderLockedError):
            cancel_order(self.order)
        self.client.force_login(self.maria)
        self.assertRedirects(self.client.post(self.cancel_url), self.detail_url)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    def test_shipped_order_is_locked(self):
        """A shipped order cannot be changed or cancelled."""
        Order.objects.filter(pk=self.order.pk).update(status=Order.Status.SHIPPED)
        self.client.force_login(self.maria)
        for url in (self.edit_url, self.cancel_url):
            self.assertRedirects(self.client.get(url), self.detail_url)
            self.assertRedirects(self.client.post(url, NEW_ADDRESS), self.detail_url)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.SHIPPED)
        self.assertEqual(self.order.shipping_address, "1 Example Street")

    def test_cancel_skips_deleted_product(self):
        """A line whose product was deleted is left out of the restock."""
        self.product.delete()
        order = cancel_order(self.order)
        self.assertEqual(order.status, Order.Status.CANCELLED)
