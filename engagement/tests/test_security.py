"""Security tests for ratings and the wishlist.

Ann is the victim, Bob the attacker. Both endpoints take a product from the
URL and the person from the session; nothing in the request says "whose".
"""

import json

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from catalog.tests.test_models import make_product
from engagement.models import Rating, WishlistItem


@override_settings(SECURE_SSL_REDIRECT=False)
class EngagementOwnershipTests(TestCase):
    """Ann rated and wishlisted a product; every request is sent by Bob."""

    def setUp(self):
        """Create the two accounts, Ann's rating and wishlist line; log Bob in."""
        self.product = make_product()
        self.ann = User.objects.create_user(username="ann")
        self.bob = User.objects.create_user(username="bob")
        Rating.objects.create(
            user=self.ann, product=self.product, stars=5, review="Ann's private words"
        )
        WishlistItem.objects.create(user=self.ann, product=self.product)
        self.client.force_login(self.bob)

    def rate(self, body):
        """POST a JSON body to the rating endpoint of the product."""
        return self.client.post(
            reverse("rate_product", args=[self.product.slug]),
            json.dumps(body),
            content_type="application/json",
        )

    def test_rating_cannot_be_written_in_another_name(self):
        """Attack: adding "user": <Ann's id> to the JSON to overwrite her rating.

        The endpoint never reads a user from the body. Bob's request makes
        a rating of his own and leaves Ann's five stars alone.
        """
        response = self.rate(
            {"stars": 1, "review": "bad", "user": self.ann.pk, "user_id": self.ann.pk}
        )
        self.assertEqual(response.status_code, 200)
        ann_rating = Rating.objects.get(user=self.ann)
        self.assertEqual(ann_rating.stars, 5)
        self.assertEqual(ann_rating.review, "Ann's private words")
        self.assertEqual(Rating.objects.get(user=self.bob).stars, 1)

    def test_one_person_cannot_stuff_the_average(self):
        """Attack: rating the same product many times to move its average.

        Ten requests from Bob still count as one rating.
        """
        for _ in range(10):
            self.rate({"stars": 1})
        self.assertEqual(Rating.objects.filter(product=self.product).count(), 2)

    def test_wishlist_toggle_never_removes_another_persons_item(self):
        """Attack: toggling the wishlist to take a product off somebody else's list.

        Bob toggles twice (add, remove). Ann's line is still there.
        """
        url = reverse("toggle_wishlist", args=[self.product.slug])
        self.client.post(url, {"user": self.ann.pk})
        self.client.post(url, {"user": self.ann.pk})
        self.assertTrue(WishlistItem.objects.filter(user=self.ann).exists())
        self.assertFalse(WishlistItem.objects.filter(user=self.bob).exists())

    def test_another_persons_review_is_not_shown_to_me(self):
        """Attack: reading what another customer wrote, from my own pages.

        The product page lists every written review in public (FR-RAT), but
        fills the form with the visitor's own review only, and the dashboard
        lists only the visitor's ratings.
        """
        page = self.client.get(reverse("product_detail", args=[self.product.slug]))
        form = page.content.decode().split('id="rating-form"')[1].split("</form>")[0]
        self.assertNotIn("private words", form)
        self.assertNotContains(self.client.get(reverse("dashboard")), "private words")

    def test_json_answer_holds_no_personal_data(self):
        """Attack: learning who rated a product from the endpoint's answer.

        The answer holds the average and the count, nothing about people.
        """
        response = self.rate({"stars": 3})
        self.assertEqual(sorted(response.json()), ["average", "count"])

    def test_hidden_product_cannot_be_rated_or_wishlisted(self):
        """Attack: probing for withdrawn products through the JSON endpoints.

        A hidden product answers 404, exactly like one that does not exist.
        """
        hidden = make_product(name="Old", slug="old", is_active=False)
        for name in ("rate_product", "toggle_wishlist"):
            for slug in (hidden.slug, "no-such-product"):
                with self.subTest(endpoint=name, slug=slug):
                    response = self.client.post(
                        reverse(name, args=[slug]),
                        json.dumps({"stars": 5}),
                        content_type="application/json",
                    )
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.json(), {"error": "Product not found."})
