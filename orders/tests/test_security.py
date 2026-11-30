"""Security tests for the cart, checkout and order pages.

Two customers, Ann and Bob. Ann is the victim, Bob the attacker: he is
logged in with his own, valid account and tries to reach Ann's cart and
orders, or to change what he pays.
"""

from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from catalog.tests.test_models import make_product
from orders.models import CartItem, Order
from orders.services import add_to_cart, checkout
from orders.tests.test_checkout import CHECKOUT_FORM

SHIPPING = {"shipping_name": "Ann Smith", "shipping_address": "1 Secret Lane"}
FORM = {**CHECKOUT_FORM, "shipping_name": "Ann Smith", "shipping_line1": "1 Secret Lane"}


@override_settings(SECURE_SSL_REDIRECT=False)
class OrderOwnershipTests(TestCase):
    """Ann has a cart and an order; every request is sent by Bob."""

    def setUp(self):
        """Ann buys one keyboard and puts two more in her cart; Bob logs in."""
        self.product = make_product(stock=50)
        self.ann = User.objects.create_user(username="ann")
        self.bob = User.objects.create_user(username="bob")
        add_to_cart(self.ann, self.product, 1)
        self.ann_order = checkout(self.ann, SHIPPING)
        add_to_cart(self.ann, self.product, 2)
        self.client.force_login(self.bob)

    def test_guessing_order_numbers_finds_nothing(self):
        """Attack: changing the number in /orders/<id>/ to read other orders.

        Bob tries every id from 0 to 50. He owns no order, so each answer
        must be 404, the same answer as for a number that does not exist;
        that way he cannot even learn which numbers are taken.
        """
        for pk in range(0, 51):
            response = self.client.get(reverse("order_detail", args=[pk]))
            self.assertEqual(response.status_code, 404, f"order {pk} was served")

    def test_other_persons_address_is_never_on_my_pages(self):
        """Attack: finding somebody's name and address on a page of my own.

        Ann's shipping details must not appear on Bob's order list, cart,
        checkout or dashboard.
        """
        add_to_cart(self.bob, self.product, 1)  # so that checkout shows its form
        for name in ("order_list", "cart", "checkout", "dashboard"):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "Secret Lane")
                self.assertNotContains(response, "Ann Smith")

    def test_order_of_a_deleted_account_belongs_to_nobody(self):
        """Attack: reading orders left behind by a deleted account.

        When an account is deleted its orders stay, with no owner. Such an
        order must not become visible to whoever asks for it.
        """
        self.ann.delete()
        self.ann_order.refresh_from_db()
        self.assertIsNone(self.ann_order.user)
        response = self.client.get(reverse("order_detail", args=[self.ann_order.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertNotContains(self.client.get(reverse("order_list")), "Order #")

    def test_changing_my_cart_never_touches_another_cart(self):
        """Attack: emptying or changing another customer's cart.

        The cart URLs carry a product, never a cart or user id, so the only
        cart Bob can reach is his own. He sets the same product to 5 and
        then removes it; Ann's line still says 2.
        """
        url = reverse("cart_update", args=[self.product.slug])
        self.client.post(url, {"quantity": "5"})
        self.client.post(url, {"quantity": "0"})
        ann_line = CartItem.objects.get(cart__user=self.ann)
        self.assertEqual(ann_line.quantity, 2)

    def test_cart_and_user_ids_in_the_post_are_ignored(self):
        """Attack: adding "user" or "cart" fields to the form to aim at Ann.

        Fields the form does not have are never read; the product lands in
        Bob's own cart.
        """
        ann_cart = self.ann.cart
        self.client.post(
            reverse("cart_add", args=[self.product.slug]),
            {"quantity": "1", "user": self.ann.pk, "cart": ann_cart.pk},
        )
        self.assertEqual(CartItem.objects.get(cart__user=self.ann).quantity, 2)
        self.assertEqual(CartItem.objects.get(cart__user=self.bob).quantity, 1)

    def test_my_checkout_buys_only_my_cart(self):
        """Attack: checking out so that another customer's cart is ordered or lost.

        Bob checks out one keyboard. Ann's cart is untouched and the new
        order belongs to Bob.
        """
        add_to_cart(self.bob, self.product, 1)
        self.client.post(reverse("checkout"), FORM)
        self.assertEqual(CartItem.objects.get(cart__user=self.ann).quantity, 2)
        order = Order.objects.get(user=self.bob)
        self.assertEqual(order.items.get().quantity, 1)

    def test_price_and_owner_sent_by_the_browser_are_ignored(self):
        """Attack: editing the checkout form to pay 1 cent or to bill somebody else.

        Bob posts total, price, status and user next to the shipping fields.
        The order must carry the price from the database, the normal first
        status, and Bob as its owner.
        """
        add_to_cart(self.bob, self.product, 2)
        self.client.post(
            reverse("checkout"),
            {
                **FORM,
                "total": "0.01",
                "price": "0.01",
                "price_snapshot": "0.01",
                "status": Order.Status.DELIVERED,
                "user": self.ann.pk,
            },
        )
        order = Order.objects.get(user=self.bob)
        self.assertGreater(self.product.price, Decimal("1.00"))  # not 0.01
        self.assertEqual(order.total, self.product.price * 2)
        self.assertEqual(order.items.get().price_snapshot, self.product.price)
        self.assertEqual(order.status, Order.Status.PENDING)
        # Ann still has exactly the one order she placed herself.
        self.assertEqual(Order.objects.filter(user=self.ann).count(), 1)

    def test_negative_and_huge_quantities_are_refused(self):
        """Attack: a negative quantity to get money back, or more than the stock.

        Neither request may change the cart or cause a server error.
        """
        url = reverse("cart_add", args=[self.product.slug])
        for quantity in ("-3", "0", "999999999999999999999", "1.5", "1e3", ""):
            with self.subTest(quantity=quantity):
                response = self.client.post(url, {"quantity": quantity})
                self.assertRedirects(response, reverse("cart"))
        self.assertFalse(CartItem.objects.filter(cart__user=self.bob).exists())

    def test_hidden_product_cannot_be_added_to_the_cart(self):
        """Attack: buying a product the shop has withdrawn, by typing its address."""
        hidden = make_product(name="Old", slug="old", is_active=False, stock=5)
        response = self.client.post(
            reverse("cart_add", args=[hidden.slug]), {"quantity": "1"}
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(CartItem.objects.filter(cart__user=self.bob).exists())
