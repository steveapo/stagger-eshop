"""Tests for the cart and order models."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from catalog.tests.test_models import make_product
from orders.models import Cart, CartItem, Order, OrderItem

User = get_user_model()


class CartTests(TestCase):
    """Each user has at most one cart, with one line per product."""

    def setUp(self):
        """Every test needs a user with a cart and a product."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")
        self.cart = Cart.objects.create(user=self.user)
        self.product = make_product()

    def test_user_has_one_cart(self):
        """The cart is reachable as user.cart and a second one is refused."""
        self.assertEqual(self.user.cart, self.cart)
        # atomic(): the failed insert must not break the test's own transaction.
        with self.assertRaises(IntegrityError), transaction.atomic():
            Cart.objects.create(user=self.user)

    def test_product_appears_once_per_cart(self):
        """Adding the same product again must raise the quantity, not add a line."""
        item = CartItem.objects.create(cart=self.cart, product=self.product)
        self.assertEqual(item.quantity, 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CartItem.objects.create(cart=self.cart, product=self.product)


class OrderTests(TestCase):
    """An order keeps its own copy of what was bought."""

    def setUp(self):
        """Every test needs an order with one line."""
        self.user = User.objects.create_user(username="nikos", password="pw-for-tests")
        self.product = make_product(price=Decimal("129.90"))
        self.order = Order.objects.create(
            user=self.user,
            total=Decimal("259.80"),
            shipping_name="Nikos P.",
            shipping_address="1 Example Street, Athens",
        )
        self.item = OrderItem.objects.create(
            order=self.order,
            product=self.product,
            name_snapshot=self.product.name,
            price_snapshot=self.product.price,
            quantity=2,
        )

    def test_new_order_is_pending(self):
        """A freshly placed order starts as pending and has a date."""
        self.assertEqual(self.order.status, Order.Status.PENDING)
        self.assertIsNotNone(self.order.created_at)

    def test_deleting_user_keeps_order(self):
        """Sales statistics survive: the order stays, without its owner."""
        self.assertEqual(str(self.order), f"Order #{self.order.pk} by nikos")
        self.user.delete()
        self.order.refresh_from_db()
        self.assertIsNone(self.order.user)
        self.assertEqual(self.order.total, Decimal("259.80"))
        self.assertEqual(self.order.items.count(), 1)
        self.assertEqual(str(self.order), f"Order #{self.order.pk} by deleted user")

    def test_deleting_product_keeps_order_item(self):
        """Order history survives: the line stays with its saved name and price."""
        self.product.delete()
        self.item.refresh_from_db()
        self.assertIsNone(self.item.product)
        self.assertEqual(self.item.name_snapshot, "Alto 65")
        self.assertEqual(self.item.price_snapshot, Decimal("129.90"))
        self.assertEqual(self.order.items.count(), 1)
