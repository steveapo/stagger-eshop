"""Tests for the cart: the two cart services and the pages that call them."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.tests.test_models import make_product
from orders.models import CartItem
from orders.services import InsufficientStockError, add_to_cart, set_quantity

User = get_user_model()


class CartServiceTests(TestCase):
    """add_to_cart and set_quantity keep the cart within the stock."""

    def setUp(self):
        """Every test needs a user and a product with 5 in stock."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")
        self.product = make_product(stock=5)

    def test_add_to_cart_accumulates(self):
        """Adding the same product twice gives one line with the sum."""
        add_to_cart(self.user, self.product, 1)
        item = add_to_cart(self.user, self.product, 2)
        self.assertEqual(item.quantity, 3)
        self.assertEqual(CartItem.objects.filter(cart__user=self.user).count(), 1)

    def test_quantity_cannot_exceed_stock(self):
        """Asking for more than the stock is refused and changes nothing."""
        add_to_cart(self.user, self.product, 4)
        # 4 already in the cart + 2 more = 6, but only 5 exist.
        with self.assertRaises(InsufficientStockError):
            add_to_cart(self.user, self.product, 2)
        with self.assertRaises(InsufficientStockError):
            set_quantity(self.user, self.product, 6)
        self.assertEqual(CartItem.objects.get(product=self.product).quantity, 4)

    def test_add_rejects_quantity_below_one(self):
        """Zero or a negative number is not a valid amount to add."""
        with self.assertRaises(ValueError):
            add_to_cart(self.user, self.product, 0)
        with self.assertRaises(ValueError):
            add_to_cart(self.user, self.product, -1)

    def test_set_quantity_changes_the_line(self):
        """set_quantity replaces the amount instead of adding to it."""
        add_to_cart(self.user, self.product, 1)
        set_quantity(self.user, self.product, 3)
        self.assertEqual(CartItem.objects.get(product=self.product).quantity, 3)

    def test_set_quantity_zero_removes_the_line(self):
        """Quantity 0 means "take it out of the cart"."""
        add_to_cart(self.user, self.product, 2)
        set_quantity(self.user, self.product, 0)
        self.assertFalse(CartItem.objects.filter(product=self.product).exists())


class CartViewTests(TestCase):
    """The cart pages: login needed, POST only, bad input never crashes."""

    def setUp(self):
        """Every test needs a user and a product; most also need a login."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")
        self.product = make_product(stock=5)
        self.add_url = reverse("cart_add", args=[self.product.slug])
        self.update_url = reverse("cart_update", args=[self.product.slug])

    def test_urls_are_where_the_plan_says(self):
        """The orders routes live directly under the site root."""
        self.assertEqual(reverse("cart"), "/cart/")
        self.assertEqual(self.add_url, "/cart/add/alto-65/")
        self.assertEqual(self.update_url, "/cart/update/alto-65/")

    def test_anonymous_is_redirected_to_login(self):
        """Without a login, the cart pages send the visitor to the login page."""
        login_url = reverse("login")
        self.assertRedirects(
            self.client.get(reverse("cart")), f"{login_url}?next=/cart/"
        )
        for url in (self.add_url, self.update_url):
            response = self.client.post(url, {"quantity": 1})
            self.assertRedirects(response, f"{login_url}?next={url}")
        self.assertFalse(CartItem.objects.exists())

    def test_cart_changes_are_post_only(self):
        """A GET (a plain link) must never change the cart: 405."""
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.add_url).status_code, 405)
        self.assertEqual(self.client.get(self.update_url).status_code, 405)
        self.assertFalse(CartItem.objects.exists())

    def test_add_puts_the_product_in_the_cart(self):
        """A valid POST adds the line and returns to the cart page."""
        self.client.force_login(self.user)
        response = self.client.post(self.add_url, {"quantity": 2}, follow=True)
        self.assertRedirects(response, reverse("cart"))
        self.assertEqual(CartItem.objects.get(product=self.product).quantity, 2)
        self.assertContains(response, self.product.name)

    def test_update_changes_and_removes(self):
        """The update form sets a new quantity; 0 removes the line."""
        self.client.force_login(self.user)
        add_to_cart(self.user, self.product, 1)
        self.client.post(self.update_url, {"quantity": 3})
        self.assertEqual(CartItem.objects.get(product=self.product).quantity, 3)
        self.client.post(self.update_url, {"quantity": 0})
        self.assertFalse(CartItem.objects.exists())

    def test_bad_quantity_never_gives_a_500(self):
        """Nonsense quantities redirect back with a message and add nothing."""
        self.client.force_login(self.user)
        for bad in ("abc", "-1", "0", "", "9" * 40):
            response = self.client.post(self.add_url, {"quantity": bad}, follow=True)
            self.assertEqual(response.status_code, 200, msg=f"quantity={bad!r}")
        self.assertFalse(CartItem.objects.exists())
        # The update form accepts 0 (remove) but nothing else from that list.
        add_to_cart(self.user, self.product, 2)
        for bad in ("abc", "-1", "", "9" * 40):
            response = self.client.post(self.update_url, {"quantity": bad}, follow=True)
            self.assertEqual(response.status_code, 200, msg=f"quantity={bad!r}")
        self.assertEqual(CartItem.objects.get(product=self.product).quantity, 2)

    def test_too_many_shows_a_message(self):
        """More than the stock: the person is told why nothing was added."""
        self.client.force_login(self.user)
        response = self.client.post(self.add_url, {"quantity": 6}, follow=True)
        self.assertContains(response, "in stock")
        self.assertFalse(CartItem.objects.exists())

    def test_inactive_product_cannot_be_added(self):
        """A hidden product behaves as if it did not exist: 404."""
        self.client.force_login(self.user)
        hidden = make_product(name="Old Board", slug="old-board", is_active=False)
        response = self.client.post(reverse("cart_add", args=[hidden.slug]), {"quantity": 1})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(CartItem.objects.exists())

    def test_price_in_the_request_is_ignored(self):
        """The cart shows the database price, whatever the form claims."""
        self.client.force_login(self.user)
        response = self.client.post(
            self.add_url, {"quantity": 1, "price": "0.01"}, follow=True
        )
        self.assertEqual(response.context["total"], self.product.price)
