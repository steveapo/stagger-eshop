"""Tests for the category menu, the category scenes and the reviews list."""

import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from catalog.models import Brand, Category, Product
from catalog.views import DEFAULT_SCENE, REVIEWS_SHOWN, SCENES
from engagement.models import Rating


class NavData(TestCase):
    """Three top categories, two sub-categories and one product."""

    @classmethod
    def setUpTestData(cls):
        """The seed's top categories, plus sub-categories of Keyboards."""
        cls.brand = Brand.objects.create(name="Stagger", slug="stagger")
        cls.keyboards = Category.objects.create(name="Keyboards", slug="keyboards")
        cls.keycaps = Category.objects.create(name="Keycaps", slug="keycaps")
        cls.accessories = Category.objects.create(name="Accessories", slug="accessories")
        cls.field60 = Category.objects.create(
            name="Field 60", slug="field-60", parent=cls.keyboards
        )
        cls.fieldwork = Category.objects.create(
            name="Field Work", slug="field-work", parent=cls.keyboards
        )
        cls.product = Product.objects.create(
            name="Field 60 Board", slug="field-60-board", price=Decimal("120.00"),
            stock=5, brand=cls.brand, category=cls.field60,
        )


class CategoryMenuTests(NavData):
    def test_menu_lists_database_categories(self):
        # A category added after the seed (as an admin would) is in the menu.
        Category.objects.create(name="Switches", slug="switches")
        response = self.client.get(reverse("product_list"))
        for slug in ("keyboards", "keycaps", "accessories", "switches"):
            self.assertContains(response, f'href="{reverse("category", args=[slug])}"')
        # Sub-categories are not in the top row of the shop page.
        self.assertNotContains(response, reverse("category", args=["field-60"]))

    def test_more_categories_cost_no_more_queries(self):
        # Both rows of the menu come from one query, so adding categories
        # does not add queries to the page.
        url = reverse("category", args=["keyboards"])
        with CaptureQueriesContext(connection) as before:
            self.client.get(url)
        Category.objects.create(name="Gadgets", slug="gadgets")
        Category.objects.create(name="Field 80", slug="field-80", parent=self.keyboards)
        with self.assertNumQueries(len(before)):
            self.client.get(url)

    def test_parent_page_links_its_sub_categories(self):
        response = self.client.get(reverse("category", args=["keyboards"]))
        self.assertContains(response, 'aria-label="Keyboards sub-categories"')
        self.assertContains(response, reverse("category", args=["field-60"]))
        self.assertContains(response, reverse("category", args=["field-work"]))
        # The open top category is marked as this page.
        self.assertContains(
            response, f'href="{reverse("category", args=["keyboards"])}" aria-current="page"'
        )

    def test_sub_category_page_marks_itself_among_siblings(self):
        response = self.client.get(reverse("category", args=["field-60"]))
        self.assertContains(
            response, f'href="{reverse("category", args=["field-60"])}" aria-current="page"'
        )
        self.assertContains(response, reverse("category", args=["field-work"]))
        # Its parent, in the top row, is marked as holding the open page.
        self.assertContains(
            response, f'href="{reverse("category", args=["keyboards"])}" aria-current="true"'
        )

    def test_category_without_children_has_no_second_row(self):
        response = self.client.get(reverse("category", args=["keycaps"]))
        self.assertNotContains(response, "sub-categories")


class CategorySceneTests(NavData):
    def test_every_scene_file_exists(self):
        for src, _, _ in [*SCENES.values(), DEFAULT_SCENE]:
            self.assertIsNotNone(finders.find(src), src)

    def test_each_top_category_has_its_scene(self):
        for slug in ("keyboards", "keycaps", "accessories"):
            src, width, height = SCENES[slug]
            response = self.client.get(reverse("category", args=[slug]))
            self.assertContains(response, 'class="category-scene"')
            self.assertContains(response, src)
            self.assertContains(response, f'width="{width}" height="{height}" alt=""')

    def test_sub_category_uses_its_parents_scene(self):
        response = self.client.get(reverse("category", args=["field-60"]))
        self.assertContains(response, SCENES["keyboards"][0])

    def test_new_category_falls_back_to_the_neutral_scene(self):
        Category.objects.create(name="Desk Toys", slug="desk-toys")
        response = self.client.get(reverse("category", args=["desk-toys"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, DEFAULT_SCENE[0])

    def test_shop_page_has_no_scene(self):
        response = self.client.get(reverse("product_list"))
        self.assertNotContains(response, 'class="category-scene"')


class ReviewListTests(NavData):
    @classmethod
    def setUpTestData(cls):
        """Three reviewers: one with text, one with HTML, one with stars only."""
        super().setUpTestData()
        User = get_user_model()
        cls.ada = User.objects.create_user("ada", password="pw", first_name="Ada")
        cls.bob = User.objects.create_user("bob", password="pw")
        cls.cy = User.objects.create_user("cy", password="pw")
        Rating.objects.create(user=cls.ada, product=cls.product,
                              stars=Decimal("4.5"), review="Lovely board.")
        Rating.objects.create(user=cls.bob, product=cls.product,
                              stars=Decimal("2"), review="<script>alert(1)</script>")
        Rating.objects.create(user=cls.cy, product=cls.product, stars=Decimal("5"))

    def page(self):
        return self.client.get(reverse("product_detail", args=[self.product.slug]))

    def test_written_reviews_are_listed_with_name_stars_and_date(self):
        response = self.page()
        self.assertContains(response, "Lovely board.")
        self.assertContains(response, "Ada")  # first name before username
        self.assertContains(response, "4.5 out of 5")
        self.assertContains(response, "2 out of 5")

    def test_review_text_is_escaped(self):
        response = self.page()
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_rating_without_text_is_not_listed(self):
        response = self.page()
        self.assertNotContains(response, ">5 out of 5<")  # cy's stars-only rating
        self.assertEqual(response.context["reviews"][0].user, self.bob)  # newest first
        self.assertEqual(len(response.context["reviews"]), 2)

    def test_empty_state_when_no_written_reviews(self):
        Rating.objects.exclude(review="").delete()
        response = self.page()
        self.assertContains(response, "No written reviews yet.")
        self.assertNotContains(response, "data-reviews-empty hidden")

    def test_long_list_folds_behind_show_more(self):
        User = get_user_model()
        for n in range(REVIEWS_SHOWN):
            user = User.objects.create_user(f"extra{n}", password="pw")
            Rating.objects.create(user=user, product=self.product,
                                  stars=Decimal("3"), review=f"Review {n}")
        response = self.page()
        self.assertEqual(len(response.context["reviews"]), REVIEWS_SHOWN)
        self.assertContains(response, "Show 2 more reviews")


class LiveReviewTests(NavData):
    """What engagement.js needs to show a saved review without a reload."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            "dee", password="pw", first_name="Dee"
        )
        self.client.force_login(self.user)
        self.url = reverse("rate_product", args=[self.product.slug])

    def rate(self, payload):
        return self.client.post(self.url, json.dumps(payload),
                                content_type="application/json")

    def page(self):
        return self.client.get(reverse("product_detail", args=[self.product.slug]))

    def test_answer_has_the_new_average_and_count_only(self):
        # The script takes the stars and words from the form it sent; the
        # answer adds the totals and nothing about people.
        response = self.rate({"stars": 3.5, "review": "Solid"})
        self.assertEqual(response.json(), {"average": 3.5, "count": 1})

    def test_page_holds_an_empty_review_in_the_users_name(self):
        response = self.page()
        self.assertContains(response, '<template id="review-template">')
        template = response.content.decode().split('<template id="review-template">')[1]
        self.assertIn("data-review-mine", template)
        self.assertIn("Dee", template)

    def test_own_review_is_marked_and_others_are_not(self):
        other = get_user_model().objects.create_user("eve", password="pw")
        Rating.objects.create(user=other, product=self.product,
                              stars=Decimal("3"), review="Eve wrote this")
        self.rate({"stars": 4, "review": "Dee wrote this"})
        listed = self.page().content.decode().split("<template")[0]
        self.assertEqual(listed.count("data-review-mine"), 1)
        mine = listed.split("data-review-mine")[1]
        self.assertIn("Dee wrote this", mine)

    def test_visitor_gets_no_template(self):
        self.client.logout()
        self.assertNotContains(self.page(), "review-template")

    def test_errors_stay_json(self):
        response = self.rate({"stars": 9})
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())
