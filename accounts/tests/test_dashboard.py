"""Tests for the personal dashboard: a person sees their own activity only."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.tests.test_models import make_product
from engagement.models import ProductView, Rating, WishlistItem
from orders.models import Order, OrderItem

User = get_user_model()


def product(name, **changes):
    """Create a product called `name`; the slug is made from the name."""
    return make_product(name=name, slug=name.lower().replace(" ", "-"), **changes)


def give_activity(user, product):
    """Let the user view, rate, wishlist and buy the product. Returns the order."""
    ProductView.objects.create(user=user, product=product)
    Rating.objects.create(user=user, product=product, stars=5)
    WishlistItem.objects.create(user=user, product=product)
    order = Order.objects.create(
        user=user, total=product.price, shipping_name="Name", shipping_address="Street"
    )
    OrderItem.objects.create(
        order=order,
        product=product,
        name_snapshot=product.name,
        price_snapshot=product.price,
    )
    return order


class DashboardTests(TestCase):
    """Maria looks at her dashboard; Nikos is another customer."""

    def setUp(self):
        """Two users without any activity."""
        self.maria = User.objects.create_user(username="maria", password="pw-for-tests")
        self.nikos = User.objects.create_user(username="nikos", password="pw-for-tests")
        self.url = reverse("dashboard")

    def test_dashboard_requires_login(self):
        """An anonymous visitor is sent to the login page."""
        self.assertEqual(self.url, "/dashboard/")
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")

    def test_dashboard_shows_only_own_activity(self):
        """Every list holds Maria's rows and none of Nikos's."""
        marias = product("Maria board")
        nikos = product("Nikos board")
        marias_order = give_activity(self.maria, marias)
        give_activity(self.nikos, nikos)

        self.client.force_login(self.maria)
        context = self.client.get(self.url).context

        self.assertEqual(list(context["recent_views"]), [marias])
        self.assertEqual([r.product for r in context["my_ratings"]], [marias])
        self.assertEqual([r.user for r in context["my_ratings"]], [self.maria])
        self.assertEqual(list(context["my_orders"]), [marias_order])
        self.assertEqual([w.product for w in context["wishlist"]], [marias])
        self.assertEqual([w.user for w in context["wishlist"]], [self.maria])
        # The suggestions are made for Maria: what she bought is left out,
        # what only Nikos bought may be suggested to her.
        self.assertEqual(context["recommended"], [nikos])

    def test_other_users_product_names_are_not_on_the_page(self):
        """Nothing of Nikos's activity is printed, apart from suggestions."""
        nikos = product("Nikos board", stock=0)  # sold out: never suggested
        give_activity(self.nikos, nikos)
        self.client.force_login(self.maria)
        self.assertNotContains(self.client.get(self.url), "Nikos board")

    def test_dashboard_empty_state_renders(self):
        """A new user gets the page with empty lists and friendly texts."""
        self.client.force_login(self.maria)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        for name in ("recent_views", "my_ratings", "my_orders", "wishlist", "recommended"):
            self.assertEqual(len(response.context[name]), 0, name)
        self.assertContains(response, "You have not viewed any products yet.")
        self.assertContains(response, "You have no orders yet.")

    def test_recent_views_are_distinct_newest_first_and_at_most_eight(self):
        """Ten products viewed, the first one twice: eight rows, no repeats."""
        products = [product(f"Board {number}") for number in range(10)]
        for each in products:
            ProductView.objects.create(user=self.maria, product=each)
        # Viewing the oldest again makes it the newest.
        ProductView.objects.create(user=self.maria, product=products[0])

        self.client.force_login(self.maria)
        recent = list(self.client.get(self.url).context["recent_views"])

        self.assertEqual(len(recent), 8)
        self.assertEqual(len(set(recent)), 8)
        self.assertEqual(recent[0], products[0])
        self.assertEqual(recent[1], products[9])

    def test_query_count_is_bounded(self):
        """The number of queries does not grow from 1 product to 12."""
        give_activity(self.maria, product("First board"))
        self.client.force_login(self.maria)
        # 13 at first: with nothing to rank, the suggestions take one more
        # query for the newest products (recommender fallback).
        with self.assertNumQueries(13):
            self.client.get(self.url)
        for number in range(12):
            give_activity(self.maria, product(f"Board {number}"))
            give_activity(self.nikos, product(f"Other {number}"))
        with self.assertNumQueries(12):
            self.client.get(self.url)


class RecommendationsByRoleTests(TestCase):
    """Suggestions are for people who shop, not for the administrator."""

    def setUp(self):
        """One product that could be suggested."""
        product("Some board")
        self.url = reverse("dashboard")

    def test_admin_sees_no_recommendations(self):
        """The administrator's dashboard has no "Recommended for you" section."""
        admin = User.objects.create_user(
            username="boss", password="pw-for-tests", role=User.Role.ADMIN
        )
        self.client.force_login(admin)
        response = self.client.get(self.url)
        self.assertEqual(response.context["recommended"], [])
        self.assertNotContains(response, "Recommended for you")

    def test_customer_and_staff_still_see_recommendations(self):
        """A customer and a privileged staff member both get the section."""
        for role in (User.Role.USER, User.Role.PRIVILEGED):
            person = User.objects.create_user(
                username=role, password="pw-for-tests", role=role
            )
            self.client.force_login(person)
            self.assertContains(self.client.get(self.url), "Recommended for you")
