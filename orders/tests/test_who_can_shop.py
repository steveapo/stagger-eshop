"""Only customers shop: staff and administrators get no cart, orders or suggestions.

The rule is User.can_shop. These tests check every place that follows it:
the cart and order endpoints, the buttons and links of the pages, the
suggestions and the demo data.
"""

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape

from accounts.mixins import STAFF_CANNOT_SHOP
from accounts.models import User
from catalog.tests.test_models import make_product
from engagement.models import ProductView, Rating, SearchLog, WishlistItem
from orders.models import CartItem, Order
from orders.tests.test_checkout import CHECKOUT_FORM

STAFF_ROLES = (User.Role.PRIVILEGED, User.Role.ADMIN)


class WhoCanShopTests(TestCase):
    """A customer, a privileged staff member and an administrator."""

    def setUp(self):
        """One product in stock, and one pending order per person."""
        self.product = make_product(name="Nova 75", slug="nova-75", stock=5)
        self.people = {
            role: User.objects.create_user(username=f"{role}-person", role=role)
            for role in (User.Role.USER, *STAFF_ROLES)
        }
        # Old orders of staff (made before the rule) must not open either.
        self.orders = {
            role: Order.objects.create(
                user=person, total=1, shipping_name="Name", shipping_address="Street"
            )
            for role, person in self.people.items()
        }

    def endpoints(self, role):
        """(method, url, data) for every cart and order route."""
        slug = self.product.slug
        pk = self.orders[role].pk
        return [
            ("get", reverse("cart"), None),
            ("post", reverse("cart_add", args=[slug]), {"quantity": "1"}),
            ("get", reverse("cart_add", args=[slug]), None),
            ("post", reverse("cart_update", args=[slug]), {"quantity": "2"}),
            ("get", reverse("checkout"), None),
            ("post", reverse("checkout"), CHECKOUT_FORM),
            ("get", reverse("order_list"), None),
            ("get", reverse("order_detail", args=[pk]), None),
            ("get", reverse("order_confirmation", args=[pk]), None),
            ("get", reverse("order_edit", args=[pk]), None),
            ("post", reverse("order_edit", args=[pk]), CHECKOUT_FORM),
            ("get", reverse("order_cancel", args=[pk]), None),
            ("post", reverse("order_cancel", args=[pk]), None),
        ]

    def test_staff_and_admin_are_refused_at_every_cart_and_order_endpoint(self):
        """403 with the reason, and nothing changes in the database."""
        for role in STAFF_ROLES:
            self.client.force_login(self.people[role])
            for method, url, data in self.endpoints(role):
                with self.subTest(role=role, method=method, url=url):
                    response = getattr(self.client, method)(url, data or {})
                    self.assertEqual(response.status_code, 403)
                    self.assertContains(response, escape(STAFF_CANNOT_SHOP), status_code=403)
        self.assertFalse(CartItem.objects.exists())
        self.assertEqual(Order.objects.count(), 3)
        self.assertFalse(Order.objects.exclude(status=Order.Status.PENDING).exists())

    def test_customer_can_still_buy(self):
        """Add to cart, check out, open and cancel the order."""
        self.client.force_login(self.people[User.Role.USER])
        self.assertEqual(self.client.get(reverse("cart")).status_code, 200)
        self.client.post(reverse("cart_add", args=[self.product.slug]), {"quantity": "2"})
        response = self.client.post(reverse("checkout"), CHECKOUT_FORM)
        order = Order.objects.filter(user=self.people[User.Role.USER]).latest("pk")
        self.assertRedirects(response, reverse("order_confirmation", args=[order.pk]))
        self.assertEqual(order.items.get().quantity, 2)
        self.assertEqual(self.client.get(reverse("order_list")).status_code, 200)
        response = self.client.post(reverse("order_cancel", args=[order.pk]))
        self.assertRedirects(response, reverse("order_detail", args=[order.pk]))

    def test_staff_see_no_cart_orders_or_buttons(self):
        """No cart in the menu, no Orders link, no Add to cart; a note on the product page."""
        for role in STAFF_ROLES:
            self.client.force_login(self.people[role])
            with self.subTest(role=role):
                shop = self.client.get(reverse("product_list"))
                self.assertNotContains(shop, 'class="nav-cart"')
                self.assertNotContains(shop, 'id="mini-cart"')
                self.assertNotContains(shop, reverse("order_list"))
                self.assertNotContains(shop, "data-cart-add")

                page = self.client.get(reverse("product_detail", args=[self.product.slug]))
                self.assertNotContains(page, "data-cart-add")
                self.assertContains(page, "Staff accounts can't order.")

                home = self.client.get(reverse("home"))
                self.assertNotContains(home, "Track my order")

                dashboard = self.client.get(reverse("dashboard"))
                self.assertNotContains(dashboard, "Your latest orders")
                self.assertNotContains(dashboard, "Recommended for you")
                # The shop overview replaces the customer lists: not even queried.
                self.assertNotIn("recommended", dashboard.context)
                self.assertNotIn("my_orders", dashboard.context)

                profile = self.client.get(reverse("profile"))
                self.assertNotContains(profile, "Your orders")

    def test_customer_and_visitor_still_see_cart_and_buttons(self):
        """The rule hides nothing from a customer or an anonymous visitor."""
        shop = self.client.get(reverse("product_list"))
        self.assertContains(shop, 'class="nav-cart"')
        self.assertContains(shop, "data-cart-add")

        self.client.force_login(self.people[User.Role.USER])
        shop = self.client.get(reverse("product_list"))
        self.assertContains(shop, 'id="mini-cart"')
        self.assertContains(shop, reverse("order_list"))
        self.assertContains(shop, "data-cart-add")
        page = self.client.get(reverse("product_detail", args=[self.product.slug]))
        self.assertContains(page, "data-cart-add")
        self.assertNotContains(page, "Staff accounts can")
        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, "Your latest orders")
        self.assertContains(dashboard, "Recommended for you")


class DemoDataTests(TestCase):
    """seed_demo gives the staff and admin demo accounts no shopping history."""

    def test_demo_staff_and_admin_have_no_orders_cart_or_activity(self):
        call_command("seed_demo", verbosity=0)
        for username in ("staff_demo", "admin_demo"):
            user = User.objects.get(username=username)
            with self.subTest(username=username):
                self.assertFalse(user.can_shop)
                self.assertFalse(Order.objects.filter(user=user).exists())
                self.assertFalse(CartItem.objects.filter(cart__user=user).exists())
                self.assertFalse(Rating.objects.filter(user=user).exists())
                self.assertFalse(WishlistItem.objects.filter(user=user).exists())
                self.assertFalse(ProductView.objects.filter(user=user).exists())
                self.assertFalse(SearchLog.objects.filter(user=user).exists())
