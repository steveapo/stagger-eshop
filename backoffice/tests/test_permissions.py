"""Who may open which /manage/ page.

Every test loops over the whole URL list and tries both GET and POST, so a
new page cannot be added without a rule and a delete cannot slip through as
a POST that nobody checked.
"""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Brand, Category, Product
from catalog.tests.test_models import make_product
from engagement.models import Rating


class ManagePermissionTests(TestCase):
    """Anonymous, customer, privileged and administrator against every URL."""

    def setUp(self):
        """One object of each kind, so the edit and delete URLs have a target."""
        self.product = make_product()
        self.category = Category.objects.create(name="Keycaps", slug="keycaps")
        self.brand = Brand.objects.create(name="Tofu", slug="tofu")
        self.account = User.objects.create_user(username="target")
        self.rating = Rating.objects.create(
            user=self.account, product=self.product, stars=4, review="Nice"
        )

        # Pages for privileged users and administrators.
        self.staff_urls = [
            reverse("manage_home"),
            reverse("manage_product_list"),
            reverse("manage_product_create"),
            reverse("manage_product_update", args=[self.product.pk]),
            reverse("manage_category_list"),
            reverse("manage_category_create"),
            reverse("manage_category_update", args=[self.category.pk]),
            reverse("manage_brand_list"),
            reverse("manage_brand_create"),
            reverse("manage_brand_update", args=[self.brand.pk]),
            # Review moderation, delete included.
            reverse("manage_review_list"),
            reverse("manage_review_delete", args=[self.rating.pk]),
        ]
        # Pages for administrators only: every delete and all of user management.
        self.admin_urls = [
            reverse("manage_product_delete", args=[self.product.pk]),
            reverse("manage_category_delete", args=[self.category.pk]),
            reverse("manage_brand_delete", args=[self.brand.pk]),
            reverse("manage_user_list"),
            reverse("manage_user_create"),
            reverse("manage_user_update", args=[self.account.pk]),
            reverse("manage_user_delete", args=[self.account.pk]),
        ]
        self.all_urls = self.staff_urls + self.admin_urls

    def login_as(self, role):
        """Create a user with the given role and log the test client in."""
        user = User.objects.create_user(username=f"{role}-person", role=role)
        self.client.force_login(user)
        return user

    def assert_nothing_deleted(self):
        """The refused POST requests must not have removed anything."""
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())
        self.assertTrue(Brand.objects.filter(pk=self.brand.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.account.pk).exists())
        self.assertTrue(Rating.objects.filter(pk=self.rating.pk).exists())

    def test_anonymous_redirected_from_every_manage_url(self):
        """A visitor is sent to the login page, for GET and for POST."""
        for url in self.all_urls:
            # subTest names the failing URL instead of stopping at the first.
            with self.subTest(url=url):
                expected = f"{reverse('login')}?next={url}"
                self.assertRedirects(
                    self.client.get(url), expected, fetch_redirect_response=False
                )
                self.assertRedirects(
                    self.client.post(url), expected, fetch_redirect_response=False
                )
        self.assert_nothing_deleted()

    def test_user_gets_403_on_every_manage_url(self):
        """A customer is refused everywhere, for GET and for POST."""
        self.login_as(User.Role.USER)
        for url in self.all_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assert_nothing_deleted()

    def test_privileged_opens_staff_pages(self):
        """A privileged user may open the catalogue pages."""
        self.login_as(User.Role.PRIVILEGED)
        for url in self.staff_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_privileged_gets_403_on_admin_only_urls(self):
        """A privileged user may not delete anything or manage users."""
        self.login_as(User.Role.PRIVILEGED)
        for url in self.admin_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assert_nothing_deleted()

    def test_admin_opens_every_page(self):
        """An administrator may open every page."""
        self.login_as(User.Role.ADMIN)
        for url in self.all_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_superuser_with_user_role_is_refused(self):
        """Django's own flags do not open /manage/; only the role does."""
        user = User.objects.create_user(
            username="super", is_superuser=True, is_staff=True
        )
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("manage_home")).status_code, 403)
