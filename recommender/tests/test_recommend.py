"""Tests for recommend(): which products it suggests and in what order."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.models import Brand, Product
from catalog.tests.test_models import make_product
from engagement.models import ProductView, Rating, SearchLog
from orders.models import Order, OrderItem
from recommender.services import WEIGHTS, recommend

User = get_user_model()


def product(name, **changes):
    """Create a product called `name`; the slug is made from the name."""
    return make_product(name=name, slug=name.lower().replace(" ", "-"), **changes)


def view(product, user=None, times=1):
    """Store `times` visits to a product page, by a user or by a stranger."""
    for _ in range(times):
        ProductView.objects.create(product=product, user=user)


class RecommendTests(TestCase):
    """Maria is the person the suggestions are for; Nikos is another shopper."""

    def setUp(self):
        """Two users and no activity yet."""
        self.maria = User.objects.create_user(username="maria", password="pw-for-tests")
        self.nikos = User.objects.create_user(username="nikos", password="pw-for-tests")

    def test_weights_are_the_agreed_ones(self):
        """Co-view counts most, then affinity, then popularity."""
        self.assertEqual(WEIGHTS, {"co_view": 3, "affinity": 2, "popularity": 1})

    def test_new_user_gets_popularity_fallback(self):
        """With no history of her own, Maria gets the most viewed products first."""
        quiet = product("Quiet board")
        busy = product("Busy board")
        view(quiet, times=1)
        view(busy, times=3)
        self.assertEqual(recommend(self.maria), [busy, quiet])

    def test_anonymous_user_gets_popularity_and_does_not_crash(self):
        """A visitor who is not logged in gets the same popularity ranking."""
        quiet = product("Quiet board")
        busy = product("Busy board")
        view(quiet, times=1)
        view(busy, times=3)
        self.assertEqual(recommend(AnonymousUser()), [busy, quiet])

    def test_co_view_boosts_related_product(self):
        """What Nikos viewed next to Maria's product beats a more viewed one."""
        seen = product("Seen board")
        related = product("Related board")
        popular = product("Popular board")
        view(seen, user=self.maria)
        view(seen, user=self.nikos)
        view(related, user=self.nikos)
        view(popular, times=2)
        result = recommend(self.maria, exclude_product=seen)
        self.assertEqual(result, [related, popular])

    def test_affinity_from_high_rating_same_switch_type(self):
        """After 5 stars for a linear board, another linear board comes first."""
        loved = product("Loved board", switch_type="linear")
        same_feel = product("Same feel board", switch_type="linear")
        # Another brand too, so that it shares nothing with the loved board.
        clack = Brand.objects.create(name="Clack", slug="clack")
        other_feel = product("Other feel board", switch_type="clicky", brand=clack)
        Rating.objects.create(user=self.maria, product=loved, stars=5)
        view(other_feel)
        result = recommend(self.maria, exclude_product=loved)
        self.assertEqual(result, [same_feel, other_feel])

    def test_low_rating_gives_no_affinity(self):
        """Two stars say nothing about what Maria likes."""
        disliked = product("Disliked board", switch_type="linear")
        same_feel = product("Same feel board", switch_type="linear")
        Rating.objects.create(user=self.maria, product=disliked, stars=2)
        # Only the (low) rating itself counts, as popularity: no affinity
        # lifts the board with the same switches into the list.
        self.assertNotIn(same_feel, recommend(self.maria))

    def test_search_term_matches_brand(self):
        """Maria searched for a brand, so its products come first."""
        tofu = Brand.objects.create(name="Tofu Works", slug="tofu-works")
        searched = product("Searched board", brand=tofu)
        popular = product("Popular board")
        SearchLog.objects.create(user=self.maria, term="tofu", result_count=1)
        view(popular)
        self.assertEqual(recommend(self.maria), [searched, popular])

    def test_excludes_purchased_and_current_and_inactive(self):
        """Bought, currently open, hidden and sold-out products are left out."""
        bought = product("Bought board")
        current = product("Current board")
        hidden = product("Hidden board", is_active=False)
        sold_out = product("Sold out board", stock=0)
        fine = product("Fine board")
        for each in (bought, current, hidden, sold_out, fine):
            view(each)
        order = Order.objects.create(
            user=self.maria, total=bought.price, shipping_name="M", shipping_address="A"
        )
        OrderItem.objects.create(
            order=order,
            product=bought,
            name_snapshot=bought.name,
            price_snapshot=bought.price,
        )
        # An order line whose product was deleted later must not break anything.
        OrderItem.objects.create(
            order=order, product=None, name_snapshot="Gone", price_snapshot=1
        )
        self.assertEqual(recommend(self.maria, exclude_product=current), [fine])

    def test_limit_respected(self):
        """Never more products than asked for."""
        for number in range(8):
            view(product(f"Board {number}"))
        self.assertEqual(len(recommend(self.maria)), 6)
        self.assertEqual(len(recommend(self.maria, limit=3)), 3)

    def test_no_data_at_all_suggests_the_newest_products(self):
        """Products exist, but nobody viewed or rated anything: newest first."""
        older = product("Older board")
        newer = product("Newer board")
        Product.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(days=1))
        self.assertEqual(recommend(self.maria), [newer, older])
        self.assertEqual(recommend(AnonymousUser()), [newer, older])

    def test_empty_only_when_nothing_can_be_bought(self):
        """No active product in stock: nothing to suggest."""
        product("Sold out board", stock=0)
        product("Hidden board", is_active=False)
        self.assertEqual(recommend(AnonymousUser()), [])

    def test_popularity_blends_stars_and_views(self):
        """A rarely seen but loved board beats a busy one nobody liked."""
        busy = product("Busy board")
        loved = product("Loved board")
        view(busy, times=10)
        view(loved, times=3)
        Rating.objects.create(user=self.nikos, product=busy, stars=1)
        Rating.objects.create(user=self.nikos, product=loved, stars=5)
        # busy  = 0.5 * 10/10 + 0.5 * 1/5 = 0.5  + 0.1 = 0.6
        # loved = 0.5 *  3/10 + 0.5 * 5/5 = 0.15 + 0.5 = 0.65
        self.assertEqual(recommend(AnonymousUser()), [loved, busy])

    def test_rated_but_never_viewed_is_suggested(self):
        """Top-rated counts on its own: no views needed."""
        rated = product("Rated board")
        Rating.objects.create(user=self.nikos, product=rated, stars=4.5)
        self.assertEqual(recommend(AnonymousUser()), [rated])

    def test_views_are_not_counted_twice_by_the_ratings_join(self):
        """Two ratings must not double a product's view count."""
        twice_rated = product("Twice rated board")
        view(twice_rated, times=3)
        Rating.objects.create(user=self.maria, product=twice_rated, stars=3)
        Rating.objects.create(user=self.nikos, product=twice_rated, stars=5)
        [result] = recommend(AnonymousUser())
        self.assertEqual((result.view_count, result.avg_stars), (3, 4.0))

    def test_query_count_does_not_grow_with_products(self):
        """Six queries for a logged-in user, two for a visitor, however many products."""
        seen = product("Seen board", switch_type="linear")
        view(seen, user=self.maria)
        view(seen, user=self.nikos)
        Rating.objects.create(user=self.maria, product=seen, stars=5)
        SearchLog.objects.create(user=self.maria, term="board", result_count=1)
        with self.assertNumQueries(6):
            recommend(self.maria)
        for number in range(60):
            extra = product(f"Extra {number}", switch_type="linear")
            view(extra, user=self.nikos)
        with self.assertNumQueries(6):
            recommend(self.maria)
        with self.assertNumQueries(2):
            recommend(AnonymousUser())


class RecommendationStripTests(TestCase):
    """The product page and the cart show the suggestions."""

    def setUp(self):
        """Maria, an open product and one other product that was viewed."""
        self.maria = User.objects.create_user(username="maria", password="pw-for-tests")
        self.current = product("Current board")
        self.other = product("Other board")
        view(self.other)

    def test_product_page_recommends_other_products(self):
        """The strip lists other products, never the one being looked at."""
        response = self.client.get(reverse("product_detail", args=[self.current.slug]))
        self.assertEqual(response.context["recommended"], [self.other])
        self.assertContains(response, "Builders also viewed")

    def test_cart_page_recommends_products(self):
        """The cart page carries a strip too."""
        self.client.force_login(self.maria)
        response = self.client.get(reverse("cart"))
        self.assertEqual(response.context["recommended"], [self.other])
        self.assertContains(response, "Other board")

    def test_strip_is_hidden_without_suggestions(self):
        """With nothing to suggest the heading is not shown at all."""
        ProductView.objects.all().delete()
        self.other.delete()
        response = self.client.get(reverse("product_detail", args=[self.current.slug]))
        self.assertEqual(response.context["recommended"], [])
        self.assertNotContains(response, "Builders also viewed")
