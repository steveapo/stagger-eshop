"""Tests for ratings, wishlists and the view and search logs."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from catalog.models import Product
from catalog.tests.test_models import make_product
from engagement.models import ProductView, Rating, SearchLog, WishlistItem

User = get_user_model()


class RatingTests(TestCase):
    """A rating is one user's 1 to 5 stars for one product."""

    def setUp(self):
        """Every test needs a product and somebody to rate it."""
        self.product = make_product()
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")

    def test_one_rating_per_user_per_product(self):
        """The database refuses a second rating from the same user."""
        Rating.objects.create(user=self.user, product=self.product, stars=4)
        # atomic(): the failed insert must not break the test's own transaction.
        with self.assertRaises(IntegrityError), transaction.atomic():
            Rating.objects.create(user=self.user, product=self.product, stars=2)

    def test_stars_must_be_between_1_and_5(self):
        """Validation (what forms run) rejects 0 and 6 and accepts 1 and 5."""
        for stars in (0, 6):
            rating = Rating(user=self.user, product=self.product, stars=stars)
            with self.assertRaises(ValidationError):
                rating.full_clean()
        for stars in (1, 5):
            Rating(user=self.user, product=self.product, stars=stars).full_clean()

    def test_database_refuses_stars_outside_1_to_5(self):
        """Even a plain create(), which skips validation, cannot store 0 or 6."""
        for stars in (0, 6):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Rating.objects.create(user=self.user, product=self.product, stars=stars)

    def test_with_rating_gives_average_and_count(self):
        """with_rating() adds the average stars and the number of ratings."""
        other = User.objects.create_user(username="nikos", password="pw-for-tests")
        Rating.objects.create(user=self.user, product=self.product, stars=5)
        Rating.objects.create(user=other, product=self.product, stars=2)
        product = Product.objects.with_rating().get(pk=self.product.pk)
        self.assertEqual(product.avg_rating, 3.5)
        self.assertEqual(product.rating_count, 2)

    def test_with_rating_on_unrated_product(self):
        """No ratings means no average (None) and a count of zero."""
        product = Product.objects.with_rating().get(pk=self.product.pk)
        self.assertIsNone(product.avg_rating)
        self.assertEqual(product.rating_count, 0)


class WishlistAndLogTests(TestCase):
    """Wishlist entries are unique; logs also work for anonymous visitors."""

    def setUp(self):
        """Every test needs a product and a user."""
        self.product = make_product(price=Decimal("89.00"))
        self.user = User.objects.create_user(username="eleni", password="pw-for-tests")

    def test_product_is_wishlisted_once_per_user(self):
        """The database refuses the same product twice on one wishlist."""
        WishlistItem.objects.create(user=self.user, product=self.product)
        with self.assertRaises(IntegrityError), transaction.atomic():
            WishlistItem.objects.create(user=self.user, product=self.product)

    def test_logs_accept_anonymous_visitors(self):
        """A view or a search without a logged-in user is still recorded."""
        view = ProductView.objects.create(product=self.product, session_key="abc123")
        search = SearchLog.objects.create(term="linear switches", result_count=3)
        self.assertIsNone(view.user)
        self.assertIsNone(search.user)

    def test_logs_survive_user_deletion(self):
        """Deleting an account keeps its view history, without the name."""
        view = ProductView.objects.create(user=self.user, product=self.product)
        self.user.delete()
        view.refresh_from_db()
        self.assertIsNone(view.user)
