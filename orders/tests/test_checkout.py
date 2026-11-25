"""Tests for checkout: turning a cart into an order, all or nothing."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.models import Product
from catalog.tests.test_models import make_product
from orders.models import CartItem, Order
from orders.services import (
    EmptyCartError,
    InsufficientStockError,
    add_to_cart,
    checkout,
)

User = get_user_model()

SHIPPING = {"shipping_name": "Maria K.", "shipping_address": "1 Example Street, Athens"}


class CheckoutServiceTests(TestCase):
    """checkout() creates the order, takes the stock and empties the cart."""

    def setUp(self):
        """Every test needs a user and two products."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")
        self.board = make_product(price=Decimal("129.90"), stock=5)
        self.caps = make_product(
            name="Dune Keycaps", slug="dune-keycaps", price=Decimal("39.50"), stock=10
        )

    def test_checkout_creates_order_items_and_decrements_stock(self):
        """One order line per cart line, with copied name and price."""
        add_to_cart(self.user, self.board, 2)
        add_to_cart(self.user, self.caps, 1)

        order = checkout(self.user, SHIPPING)

        self.assertEqual(order.user, self.user)
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(order.shipping_name, "Maria K.")
        # 2 x 129.90 + 1 x 39.50
        self.assertEqual(order.total, Decimal("299.30"))
        line = order.items.get(product=self.board)
        self.assertEqual(line.name_snapshot, "Alto 65")
        self.assertEqual(line.price_snapshot, Decimal("129.90"))
        self.assertEqual(line.quantity, 2)
        self.assertEqual(order.items.count(), 2)
        self.board.refresh_from_db()
        self.caps.refresh_from_db()
        self.assertEqual(self.board.stock, 3)
        self.assertEqual(self.caps.stock, 9)

    def test_checkout_empties_cart(self):
        """After a successful checkout the cart has no lines left."""
        add_to_cart(self.user, self.board, 1)
        checkout(self.user, SHIPPING)
        self.assertFalse(CartItem.objects.filter(cart__user=self.user).exists())

    def test_empty_cart_checkout_rejected(self):
        """Nothing in the cart means no order."""
        with self.assertRaises(EmptyCartError):
            checkout(self.user, SHIPPING)
        self.assertFalse(Order.objects.exists())

    def test_checkout_rolls_back_when_stock_drops(self):
        """If one line cannot be filled, nothing at all is changed.

        The keycaps sort after the board, so by the time checkout notices
        the problem it has already taken the board's stock. The rollback
        must give that back.
        """
        add_to_cart(self.user, self.board, 2)
        add_to_cart(self.user, self.caps, 5)
        # Somebody else bought keycaps in the meantime: only 3 are left.
        Product.objects.filter(pk=self.caps.pk).update(stock=3)

        with self.assertRaises(InsufficientStockError) as caught:
            checkout(self.user, SHIPPING)

        self.assertEqual(caught.exception.product, self.caps)
        self.assertFalse(Order.objects.exists())
        self.board.refresh_from_db()
        self.caps.refresh_from_db()
        self.assertEqual(self.board.stock, 5)  # given back by the rollback
        self.assertEqual(self.caps.stock, 3)  # unchanged, never negative
        # The cart is kept so the person can fix the quantity and try again.
        self.assertEqual(CartItem.objects.filter(cart__user=self.user).count(), 2)

    def test_price_change_after_checkout_does_not_alter_the_order(self):
        """The order keeps the price that was paid."""
        add_to_cart(self.user, self.board, 1)
        order = checkout(self.user, SHIPPING)
        Product.objects.filter(pk=self.board.pk).update(price=Decimal("999.00"))
        order.refresh_from_db()
        self.assertEqual(order.total, Decimal("129.90"))
        self.assertEqual(order.items.get().price_snapshot, Decimal("129.90"))


class CheckoutViewTests(TestCase):
    """The checkout page collects a shipping name and address, nothing else."""

    def setUp(self):
        """Every test needs a user with an address and a product."""
        self.user = User.objects.create_user(
            username="maria",
            password="pw-for-tests",
            first_name="Maria",
            last_name="Kosta",
            address_line="1 Example Street",
            city="Athens",
            postcode="10431",
        )
        self.product = make_product(stock=5)
        self.url = reverse("checkout")

    def test_url_and_login(self):
        """The page lives at /checkout/ and needs a login."""
        self.assertEqual(self.url, "/checkout/")
        self.assertRedirects(
            self.client.get(self.url), f"{reverse('login')}?next=/checkout/"
        )
        response = self.client.post(self.url, SHIPPING)
        self.assertRedirects(response, f"{reverse('login')}?next=/checkout/")
        self.assertFalse(Order.objects.exists())

    def test_form_is_prefilled_from_the_profile(self):
        """Name and address come from the account, ready to be edited."""
        self.client.force_login(self.user)
        add_to_cart(self.user, self.product, 1)
        response = self.client.get(self.url)
        self.assertContains(response, "Maria Kosta")
        self.assertContains(response, "1 Example Street")

    def test_post_creates_the_order_and_shows_it(self):
        """A valid form places the order and opens its page."""
        self.client.force_login(self.user)
        add_to_cart(self.user, self.product, 2)
        response = self.client.post(self.url, SHIPPING)
        order = Order.objects.get()
        self.assertRedirects(response, reverse("order_detail", args=[order.pk]))
        self.assertEqual(order.total, Decimal("259.80"))

    def test_missing_address_shows_the_form_again(self):
        """An empty address is a form error, not an order."""
        self.client.force_login(self.user)
        add_to_cart(self.user, self.product, 1)
        response = self.client.post(self.url, {"shipping_name": "Maria", "shipping_address": ""})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_empty_cart_goes_back_to_the_cart_with_a_message(self):
        """EmptyCartError becomes a message, never a 500."""
        self.client.force_login(self.user)
        for response in (
            self.client.get(self.url, follow=True),
            self.client.post(self.url, SHIPPING, follow=True),
        ):
            self.assertRedirects(response, reverse("cart"))
            self.assertContains(response, "cart is empty")
        self.assertFalse(Order.objects.exists())

    def test_stock_drop_goes_back_to_the_cart_with_a_message(self):
        """InsufficientStockError becomes a message, never a 500."""
        self.client.force_login(self.user)
        add_to_cart(self.user, self.product, 4)
        Product.objects.filter(pk=self.product.pk).update(stock=1)
        response = self.client.post(self.url, SHIPPING, follow=True)
        self.assertRedirects(response, reverse("cart"))
        self.assertContains(response, "in stock")
        self.assertFalse(Order.objects.exists())
