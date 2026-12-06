"""Review moderation: the staff list of ratings and deleting one."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Product
from catalog.tests.test_models import make_product
from engagement.models import Rating


class ReviewModerationTests(TestCase):
    """Two products, three ratings, one of them stars only."""

    def setUp(self):
        """Ratings from three customers on two products."""
        self.alto = make_product()
        self.nova = make_product(name="Nova 75", slug="nova-75")
        ann, bob, cat = (
            User.objects.create_user(username=name) for name in ("ann", "bob", "cat")
        )
        self.good = Rating.objects.create(
            user=ann, product=self.alto, stars=5, review="Lovely board"
        )
        self.bad = Rating.objects.create(
            user=bob, product=self.alto, stars=Decimal("2"), review="Rattly keys"
        )
        self.quiet = Rating.objects.create(user=cat, product=self.nova, stars=4)

    def login_as(self, role):
        """Create a user with the given role and log the test client in."""
        user = User.objects.create_user(username=f"{role}-person", role=role)
        self.client.force_login(user)
        return user

    def listed(self, **params):
        """The ratings the list shows for these filters."""
        response = self.client.get(reverse("manage_review_list"), params)
        self.assertEqual(response.status_code, 200)
        return set(response.context["reviews"])

    def test_privileged_sees_all_reviews(self):
        """The list shows product, user, stars and text of every rating."""
        self.login_as(User.Role.PRIVILEGED)
        response = self.client.get(reverse("manage_review_list"))
        self.assertContains(response, "Lovely board")
        self.assertContains(response, "bob")
        self.assertContains(response, "Nova 75")
        self.assertEqual(self.listed(), {self.good, self.bad, self.quiet})

    def test_filters(self):
        """By product, by "has text", and both at once."""
        self.login_as(User.Role.PRIVILEGED)
        self.assertEqual(self.listed(product=self.nova.pk), {self.quiet})
        self.assertEqual(self.listed(has_text="yes"), {self.good, self.bad})
        self.assertEqual(self.listed(has_text="no"), {self.quiet})
        self.assertEqual(
            self.listed(product=self.alto.pk, has_text="no"), set()
        )

    def test_bad_filter_value_shows_everything(self):
        """A product that does not exist is ignored, not a crash."""
        self.login_as(User.Role.PRIVILEGED)
        self.assertEqual(self.listed(product=99999), {self.good, self.bad, self.quiet})

    def test_list_is_paginated_and_keeps_filters(self):
        """Page links keep the filter in the address."""
        self.login_as(User.Role.ADMIN)
        for number in range(25):
            customer = User.objects.create_user(username=f"c{number}")
            Rating.objects.create(
                user=customer, product=self.alto, stars=3, review="ok"
            )
        response = self.client.get(
            reverse("manage_review_list"), {"has_text": "yes"}
        )
        self.assertTrue(response.context["is_paginated"])
        self.assertContains(response, "?has_text=yes&amp;page=2")

    def test_privileged_deletes_review_after_confirming(self):
        """GET asks and deletes nothing; POST deletes."""
        self.login_as(User.Role.PRIVILEGED)
        url = reverse("manage_review_delete", args=[self.bad.pk])
        self.assertContains(self.client.get(url), "Yes, delete")
        self.assertTrue(Rating.objects.filter(pk=self.bad.pk).exists())
        response = self.client.post(url)
        self.assertRedirects(response, reverse("manage_review_list"))
        self.assertFalse(Rating.objects.filter(pk=self.bad.pk).exists())

    def test_customer_gets_403(self):
        """A regular user can neither list nor delete reviews."""
        self.login_as(User.Role.USER)
        self.assertEqual(self.client.get(reverse("manage_review_list")).status_code, 403)
        url = reverse("manage_review_delete", args=[self.bad.pk])
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(Rating.objects.filter(pk=self.bad.pk).exists())

    def test_average_updates_after_delete(self):
        """The product's average is worked out from the ratings that remain."""
        self.assertEqual(Product.objects.with_rating().get(pk=self.alto.pk).avg_rating, 3.5)
        self.login_as(User.Role.PRIVILEGED)
        self.client.post(reverse("manage_review_delete", args=[self.bad.pk]))
        alto = Product.objects.with_rating().get(pk=self.alto.pk)
        self.assertEqual(alto.avg_rating, 5.0)
        self.assertEqual(alto.rating_count, 1)

    def test_nav_shows_reviews_link_to_staff(self):
        """The back-office menu links to the review list."""
        self.login_as(User.Role.PRIVILEGED)
        response = self.client.get(reverse("manage_home"))
        self.assertContains(response, reverse("manage_review_list"))
