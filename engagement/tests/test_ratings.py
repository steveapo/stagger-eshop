"""Tests for rating products, the wishlist, and the rating filter and sort."""

import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.http import QueryDict
from django.test import Client, TestCase
from django.urls import reverse

from catalog.filters import apply_filters
from catalog.models import Brand, Category, Product
from engagement.models import Rating, WishlistItem

User = get_user_model()


class EngagementData(TestCase):
    """Two users and three products shared by the test classes below."""

    @classmethod
    def setUpTestData(cls):
        """Create the users and products once for the whole class."""
        cls.user = User.objects.create_user("maria", password="test-pass-123")
        cls.other = User.objects.create_user("nikos", password="test-pass-123")
        cls.brand = Brand.objects.create(name="Keyforge", slug="keyforge")
        cls.category = Category.objects.create(name="Keyboards", slug="keyboards")
        cls.alto = cls.make("Alto 60")
        cls.meridian = cls.make("Meridian TKL")
        cls.hidden = cls.make("Hidden Board", is_active=False)

    @classmethod
    def make(cls, name, **extra):
        """Create one product; the slug is the lower-case name with dashes."""
        return Product.objects.create(
            name=name,
            slug=name.lower().replace(" ", "-"),
            brand=cls.brand,
            category=cls.category,
            price=Decimal("99.00"),
            stock=5,
            **extra,
        )

    def post_json(self, url_name, product, payload=None, client=None, **headers):
        """POST `payload` as JSON to the endpoint of `product`."""
        client = client or self.client
        return client.post(
            reverse(url_name, args=[product.slug]),
            data=json.dumps(payload if payload is not None else {}),
            content_type="application/json",
            **headers,
        )


class RatingTests(EngagementData):
    """POST /engagement/rate/<slug>/."""

    def test_anonymous_cannot_rate(self):
        response = self.post_json("rate_product", self.alto, {"stars": 5})
        self.assertEqual(response.status_code, 401)
        self.assertIn("error", response.json())
        self.assertEqual(Rating.objects.count(), 0)

    def test_valid_rating_updates_average(self):
        Rating.objects.create(user=self.other, product=self.alto, stars=2)
        self.client.force_login(self.user)
        response = self.post_json(
            "rate_product", self.alto, {"stars": 5, "review": "Great feel."}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"average": 3.5, "count": 2})
        rating = Rating.objects.get(user=self.user, product=self.alto)
        self.assertEqual(rating.stars, 5)
        self.assertEqual(rating.review, "Great feel.")

    def test_second_rating_updates_not_duplicates(self):
        self.client.force_login(self.user)
        self.post_json("rate_product", self.alto, {"stars": 2})
        response = self.post_json("rate_product", self.alto, {"stars": 4})
        self.assertEqual(response.json(), {"average": 4.0, "count": 1})
        self.assertEqual(Rating.objects.filter(user=self.user).count(), 1)

    def test_half_and_whole_stars_accepted(self):
        self.client.force_login(self.user)
        # 4.0 is how some browsers write a whole number; it is still 4.
        for stars, expected in ((0.5, "0.5"), (3.5, "3.5"), (5, "5"), (4.0, "4")):
            with self.subTest(stars=stars):
                response = self.post_json("rate_product", self.alto, {"stars": stars})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"average": stars, "count": 1})
                self.assertEqual(Rating.objects.get().stars, Decimal(expected))

    def test_average_is_rounded_to_one_decimal(self):
        # 3.5 + 4 + 4 = 11.5, divided by 3 is 3.8333...
        Rating.objects.create(user=self.other, product=self.alto, stars=4)
        third = User.objects.create_user("eleni", password="test-pass-123")
        Rating.objects.create(user=third, product=self.alto, stars=4)
        self.client.force_login(self.user)
        response = self.post_json("rate_product", self.alto, {"stars": 3.5})
        self.assertEqual(response.json(), {"average": 3.8, "count": 3})

    def test_invalid_stars_rejected(self):
        self.client.force_login(self.user)
        # True is checked too: Python counts it as the number 1.
        # NaN and Infinity are not standard JSON, but Python's reader takes them.
        for stars in (0, 6, 5.5, 3.3, 0.25, -1, "abc", "4", "3.5", None, True,
                      [4], float("nan"), float("inf")):
            with self.subTest(stars=stars):
                response = self.post_json("rate_product", self.alto, {"stars": stars})
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json())
        # A body without stars at all.
        response = self.post_json("rate_product", self.alto, {})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Rating.objects.count(), 0)

    def test_body_that_is_not_json_rejected(self):
        self.client.force_login(self.user)
        url = reverse("rate_product", args=[self.alto.slug])
        # Broken JSON, bytes that are not text, JSON that is not an object,
        # and an ordinary form post.
        for body in ("{stars: 5", b"\xff\xfe", "[5]", "5"):
            with self.subTest(body=body):
                response = self.client.post(
                    url, data=body, content_type="application/json"
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json())
        response = self.client.post(url, {"stars": "5"})
        self.assertEqual(response.status_code, 400)

    def test_invalid_review_rejected(self):
        self.client.force_login(self.user)
        for review in (123, ["a"], "x" * 2001):
            with self.subTest(review=review):
                response = self.post_json(
                    "rate_product", self.alto, {"stars": 5, "review": review}
                )
                self.assertEqual(response.status_code, 400)

    def test_inactive_product_404(self):
        self.client.force_login(self.user)
        for product_slug in (self.hidden.slug, "no-such-product"):
            for url_name in ("rate_product", "toggle_wishlist"):
                with self.subTest(slug=product_slug, url=url_name):
                    response = self.client.post(
                        reverse(url_name, args=[product_slug]),
                        data=json.dumps({"stars": 5}),
                        content_type="application/json",
                    )
                    self.assertEqual(response.status_code, 404)
                    self.assertIn("error", response.json())

    def test_get_not_allowed(self):
        self.client.force_login(self.user)
        for url_name in ("rate_product", "toggle_wishlist"):
            response = self.client.get(reverse(url_name, args=[self.alto.slug]))
            self.assertEqual(response.status_code, 405)

    def test_csrf_enforced(self):
        # The normal test client skips the CSRF check; this one does not.
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = self.post_json("rate_product", self.alto, {"stars": 5}, client)
        self.assertEqual(response.status_code, 403)
        response = self.post_json("toggle_wishlist", self.alto, client=client)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Rating.objects.count(), 0)
        self.assertEqual(WishlistItem.objects.count(), 0)

        # With the token of the product page in the X-CSRFToken header (what
        # engagement.js sends) the same request is accepted.
        page = client.get(reverse("product_detail", args=[self.alto.slug]))
        token = page.context["csrf_token"]
        response = self.post_json(
            "rate_product", self.alto, {"stars": 5}, client, HTTP_X_CSRFTOKEN=str(token)
        )
        self.assertEqual(response.status_code, 200)


class WishlistTests(EngagementData):
    """POST /engagement/wishlist/<slug>/."""

    def test_anonymous_cannot_use_wishlist(self):
        response = self.post_json("toggle_wishlist", self.alto)
        self.assertEqual(response.status_code, 401)
        self.assertIn("error", response.json())

    def test_wishlist_toggle_twice(self):
        self.client.force_login(self.user)
        response = self.post_json("toggle_wishlist", self.alto)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"in_wishlist": True})
        self.assertTrue(
            WishlistItem.objects.filter(user=self.user, product=self.alto).exists()
        )
        response = self.post_json("toggle_wishlist", self.alto)
        self.assertEqual(response.json(), {"in_wishlist": False})
        self.assertEqual(WishlistItem.objects.count(), 0)


class ProductPageTests(EngagementData):
    """What the product page offers for rating and the wishlist."""

    def test_logged_in_page_has_form_and_current_state(self):
        Rating.objects.create(user=self.user, product=self.alto, stars=4, review="Solid.")
        WishlistItem.objects.create(user=self.user, product=self.alto)
        self.client.force_login(self.user)
        response = self.client.get(reverse("product_detail", args=[self.alto.slug]))
        self.assertContains(response, reverse("rate_product", args=[self.alto.slug]))
        self.assertContains(response, reverse("toggle_wishlist", args=[self.alto.slug]))
        self.assertContains(response, 'aria-live="polite"')
        self.assertContains(response, "js/engagement.js")
        self.assertContains(response, "Solid.")
        self.assertContains(response, "Remove from wishlist")
        self.assertEqual(response.context["user_rating"].stars, 4)

    def test_anonymous_page_has_no_form(self):
        response = self.client.get(reverse("product_detail", args=[self.alto.slug]))
        self.assertNotContains(response, 'id="rating-form"')
        self.assertContains(response, reverse("login"))


class RatingFilterTests(EngagementData):
    """min_rating and sort=rating in apply_filters."""

    def names(self, query_string):
        """Run apply_filters on the active products; return the names found."""
        products = apply_filters(Product.objects.active(), QueryDict(query_string))
        return [product.name for product in products]

    def test_min_rating_filter_and_rating_sort(self):
        unrated = self.make("Coiled Cable")
        # Alto averages 3.0, Meridian 4.5, the cable has no ratings.
        Rating.objects.create(user=self.user, product=self.alto, stars=2)
        Rating.objects.create(user=self.other, product=self.alto, stars=4)
        Rating.objects.create(user=self.user, product=self.meridian, stars=5)
        Rating.objects.create(user=self.other, product=self.meridian, stars=4)

        self.assertEqual(self.names("min_rating=4"), ["Meridian TKL"])
        self.assertEqual(self.names("min_rating=3"), ["Alto 60", "Meridian TKL"])
        self.assertEqual(self.names("min_rating=5"), [])
        # Best first; products nobody rated come last.
        self.assertEqual(
            self.names("sort=rating"), ["Meridian TKL", "Alto 60", unrated.name]
        )
        # Not a whole number from 1 to 5: ignored, like every bad filter value.
        for bad in ("abc", "0", "6", "4.5", "-1", ""):
            with self.subTest(min_rating=bad):
                self.assertEqual(len(self.names(f"min_rating={bad}")), 3)

    def test_min_rating_filter_with_half_stars(self):
        # Alto averages 3.75, Meridian exactly 4.0, a single 4.5 for the cable.
        cable = self.make("Coiled Cable")
        Rating.objects.create(user=self.user, product=self.alto, stars=Decimal("3.5"))
        Rating.objects.create(user=self.other, product=self.alto, stars=4)
        Rating.objects.create(user=self.user, product=self.meridian, stars=Decimal("4.5"))
        Rating.objects.create(user=self.other, product=self.meridian, stars=Decimal("3.5"))
        Rating.objects.create(user=self.user, product=cable, stars=Decimal("4.5"))

        self.assertEqual(self.names("min_rating=4"), [cable.name, "Meridian TKL"])
        self.assertEqual(
            self.names("min_rating=3"), ["Alto 60", cable.name, "Meridian TKL"]
        )
        self.assertEqual(
            self.names("sort=rating"), [cable.name, "Meridian TKL", "Alto 60"]
        )
