"""Creating, editing and deleting through the /manage/ pages."""

import shutil
import tempfile
from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from PIL import Image

from accounts.models import User
from backoffice.forms import (
    MAX_UPLOAD_BYTES,
    ProductForm,
    UserEditForm,
    is_last_administrator,
)
from catalog.models import Brand, Category, Product, ProductImage
from catalog.tests.test_models import make_product
from orders.models import Order, OrderItem

# Uploaded test pictures go to a throwaway folder, not to the real media/.
MEDIA_DIR = tempfile.mkdtemp()


def image_file(name="photo.png", image_format="PNG"):
    """Build a real, tiny picture in memory and wrap it as an upload."""
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "red").save(buffer, image_format)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class BackofficeTestCase(TestCase):
    """Shared setup: a brand, a category and helpers to log in and post."""

    def setUp(self):
        """Every product needs a brand and a category to point at."""
        self.brand = Brand.objects.create(name="Keyforge", slug="keyforge")
        self.category = Category.objects.create(name="Keyboards", slug="keyboards")

    def login_as(self, role):
        """Create a user with the given role and log the test client in."""
        user = User.objects.create_user(username=f"{role}-person", role=role)
        self.client.force_login(user)
        return user

    def product_data(self, **changes):
        """What the product page posts: the product fields plus the image rows.

        The "images-..." keys are the formset's bookkeeping: how many image
        rows the page holds and how many of them already exist in the database.
        """
        data = {
            "name": "Nova 75",
            "slug": "nova-75",
            "description": "",
            "price": "149.00",
            "stock": "3",
            "brand": self.brand.pk,
            "category": self.category.pk,
            "colour": "",
            "layout": "",
            "switch_type": "",
            "is_active": "on",
            "images-TOTAL_FORMS": "0",
            "images-INITIAL_FORMS": "0",
        }
        data.update(changes)
        return data


@override_settings(MEDIA_ROOT=MEDIA_DIR)
class ProductCrudTests(BackofficeTestCase):
    """Products, their pictures and the upload checks."""

    @classmethod
    def tearDownClass(cls):
        """Remove the throwaway upload folder."""
        super().tearDownClass()
        shutil.rmtree(MEDIA_DIR, ignore_errors=True)

    def test_privileged_can_create_and_update_product(self):
        """A privileged user adds a product with a picture, then edits it."""
        self.login_as(User.Role.PRIVILEGED)
        response = self.client.post(
            reverse("manage_product_create"),
            self.product_data(
                **{
                    "images-TOTAL_FORMS": "1",
                    "images-0-image": image_file(),
                    "images-0-alt_text": "Nova 75 from the front",
                    "images-0-order": "0",
                }
            ),
        )
        self.assertRedirects(response, reverse("manage_product_list"))
        product = Product.objects.get(slug="nova-75")
        picture = product.images.get()
        self.assertEqual(picture.alt_text, "Nova 75 from the front")

        # Edit the price; the picture row is posted again without a new file.
        response = self.client.post(
            reverse("manage_product_update", args=[product.pk]),
            self.product_data(
                price="159.00",
                **{
                    "images-TOTAL_FORMS": "1",
                    "images-INITIAL_FORMS": "1",
                    "images-0-id": picture.pk,
                    "images-0-alt_text": "Nova 75 from the front",
                    "images-0-order": "0",
                }
            ),
        )
        self.assertRedirects(response, reverse("manage_product_list"))
        product.refresh_from_db()
        self.assertEqual(product.price, Decimal("159.00"))
        self.assertEqual(product.images.count(), 1)

    def test_privileged_cannot_delete_product_or_manage_users(self):
        """Deleting and user management stay with the administrator."""
        product = make_product(brand=self.brand, category=self.category)
        target = User.objects.create_user(username="target")
        self.login_as(User.Role.PRIVILEGED)

        response = self.client.post(reverse("manage_product_delete", args=[product.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())

        self.assertEqual(self.client.get(reverse("manage_user_list")).status_code, 403)
        response = self.client.post(
            reverse("manage_user_update", args=[target.pk]), {"role": User.Role.ADMIN}
        )
        self.assertEqual(response.status_code, 403)
        target.refresh_from_db()
        self.assertEqual(target.role, User.Role.USER)
        response = self.client.post(reverse("manage_user_delete", args=[target.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(User.objects.filter(pk=target.pk).exists())

    def test_admin_full_crud(self):
        """An administrator creates, edits and deletes a product."""
        self.login_as(User.Role.ADMIN)
        self.client.post(reverse("manage_product_create"), self.product_data())
        product = Product.objects.get(slug="nova-75")

        self.client.post(
            reverse("manage_product_update", args=[product.pk]),
            self.product_data(name="Nova 75 Pro"),
        )
        product.refresh_from_db()
        self.assertEqual(product.name, "Nova 75 Pro")

        delete_url = reverse("manage_product_delete", args=[product.pk])
        # GET only shows the confirmation page; nothing is deleted yet.
        self.assertContains(self.client.get(delete_url), "Nova 75 Pro")
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse("manage_product_list"))
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())

    def test_slug_filled_from_name_when_empty(self):
        """Leaving the slug empty builds it from the name."""
        self.login_as(User.Role.PRIVILEGED)
        self.client.post(
            reverse("manage_product_create"),
            self.product_data(name="Alto 65 Blue", slug=""),
        )
        self.assertTrue(Product.objects.filter(slug="alto-65-blue").exists())

    def assert_upload_refused(self, response, text=None):
        """The page is shown again with an error and no product was saved."""
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.exists())
        if text:
            self.assertContains(response, text)

    def test_non_image_upload_rejected(self):
        """A text file is not accepted as the product picture."""
        self.login_as(User.Role.PRIVILEGED)
        upload = SimpleUploadedFile("notes.txt", b"not a picture", "text/plain")
        response = self.client.post(
            reverse("manage_product_create"), self.product_data(iso_image=upload)
        )
        self.assert_upload_refused(response)
        self.assertTrue(response.context["form"].errors["iso_image"])

    def test_image_extension_with_other_content_rejected(self):
        """Naming a file .png and claiming image/png does not make it a picture."""
        self.login_as(User.Role.PRIVILEGED)
        fake = SimpleUploadedFile("photo.png", b"<?php echo 1; ?>", "image/png")
        response = self.client.post(
            reverse("manage_product_create"),
            self.product_data(
                **{
                    "images-TOTAL_FORMS": "1",
                    "images-0-image": fake,
                    "images-0-alt_text": "Fake",
                    "images-0-order": "0",
                }
            ),
        )
        self.assert_upload_refused(response)
        self.assertFalse(ProductImage.objects.exists())

    def test_svg_upload_rejected(self):
        """SVG is refused: it is text that can carry scripts, not pixels."""
        self.login_as(User.Role.PRIVILEGED)
        svg = SimpleUploadedFile(
            "logo.svg",
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "image/svg+xml",
        )
        response = self.client.post(
            reverse("manage_product_create"), self.product_data(iso_image=svg)
        )
        self.assert_upload_refused(response)

    def test_real_image_of_other_format_rejected(self):
        """A genuine GIF opens fine but is not one of the three allowed formats."""
        self.login_as(User.Role.PRIVILEGED)
        response = self.client.post(
            reverse("manage_product_create"),
            self.product_data(iso_image=image_file("anim.gif", "GIF")),
        )
        self.assert_upload_refused(response, "JPEG, PNG or WebP")

    def test_oversized_image_rejected(self):
        """A picture over 4 MB is refused, even though it is a real PNG."""
        self.login_as(User.Role.PRIVILEGED)
        real_png = image_file().read()
        # Padding after the picture data makes the file one byte too large.
        padding = b"\0" * (MAX_UPLOAD_BYTES - len(real_png) + 1)
        big = SimpleUploadedFile("big.png", real_png + padding, "image/png")
        response = self.client.post(
            reverse("manage_product_create"), self.product_data(iso_image=big)
        )
        self.assert_upload_refused(response, "4 MB")

    def test_deleting_product_keeps_order_items(self):
        """The order line survives the product, with its saved name and price."""
        product = make_product(brand=self.brand, category=self.category)
        order = Order.objects.create(
            total=Decimal("129.90"), shipping_name="Maria", shipping_address="Athens"
        )
        item = OrderItem.objects.create(
            order=order,
            product=product,
            name_snapshot="Alto 65",
            price_snapshot=Decimal("129.90"),
        )
        self.login_as(User.Role.ADMIN)
        self.client.post(reverse("manage_product_delete", args=[product.pk]))

        self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        item.refresh_from_db()
        self.assertIsNone(item.product)
        self.assertEqual(item.name_snapshot, "Alto 65")
        self.assertEqual(item.price_snapshot, Decimal("129.90"))

    def test_product_list_is_paginated_without_per_row_queries(self):
        """More products means more pages, not more database queries."""
        self.login_as(User.Role.PRIVILEGED)
        url = reverse("manage_product_list")
        make_product(brand=self.brand, category=self.category)
        with CaptureQueriesContext(connection) as few:
            self.client.get(url)

        for number in range(30):
            make_product(
                name=f"Board {number}",
                slug=f"board-{number}",
                brand=self.brand,
                category=self.category,
            )
        with CaptureQueriesContext(connection) as many:
            response = self.client.get(url)

        self.assertTrue(response.context["is_paginated"])
        self.assertEqual(len(few), len(many))

    def test_product_form_layout_shows_every_field_once(self):
        """The two columns hold every field of ProductForm, none twice."""
        laid_out = [
            name for row in ProductForm.MAIN_ROWS + ProductForm.SIDE_ROWS for name in row
        ]
        self.assertCountEqual(laid_out, ProductForm.Meta.fields)

    def test_product_form_shows_errors_in_its_columns(self):
        """A bad post re-renders both pages with the errors next to the fields."""
        self.login_as(User.Role.PRIVILEGED)
        product = make_product(brand=self.brand, category=self.category)
        for url in (
            reverse("manage_product_create"),
            reverse("manage_product_update", args=[product.pk]),
        ):
            response = self.client.post(url, self.product_data(name="", price="-1"))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'class="product-details"')
            self.assertContains(response, 'class="panel product-side"')
            self.assertIn("name", response.context["form"].errors)
            self.assertIn("price", response.context["form"].errors)
            self.assertContains(response, 'id="id_name_error"')


class CategoryAndBrandTests(BackofficeTestCase):
    """Categories and brands, including the ones that cannot be deleted."""

    def test_admin_full_crud_for_category(self):
        """An administrator creates, edits and deletes a category."""
        self.login_as(User.Role.ADMIN)
        self.client.post(
            reverse("manage_category_create"),
            {"name": "Switches", "slug": "", "parent": ""},
        )
        category = Category.objects.get(slug="switches")

        self.client.post(
            reverse("manage_category_update", args=[category.pk]),
            {"name": "Switch sets", "slug": "switches", "parent": self.category.pk},
        )
        category.refresh_from_db()
        self.assertEqual(category.name, "Switch sets")
        self.assertEqual(category.parent, self.category)

        response = self.client.post(
            reverse("manage_category_delete", args=[category.pk])
        )
        self.assertRedirects(response, reverse("manage_category_list"))
        self.assertFalse(Category.objects.filter(pk=category.pk).exists())

    def test_category_cannot_be_its_own_parent(self):
        """The parent list of a category does not offer the category itself."""
        self.login_as(User.Role.ADMIN)
        response = self.client.post(
            reverse("manage_category_update", args=[self.category.pk]),
            {"name": "Keyboards", "slug": "keyboards", "parent": self.category.pk},
        )
        self.assertEqual(response.status_code, 200)
        self.category.refresh_from_db()
        self.assertIsNone(self.category.parent)

    def test_deleting_category_with_products_shows_message(self):
        """A category that still holds products stays, with an explanation."""
        make_product(brand=self.brand, category=self.category)
        self.login_as(User.Role.ADMIN)
        response = self.client.post(
            reverse("manage_category_delete", args=[self.category.pk]), follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "cannot be deleted")
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())

    def test_deleting_brand_with_products_shows_message(self):
        """A brand that still has products stays, with an explanation."""
        make_product(brand=self.brand, category=self.category)
        self.login_as(User.Role.ADMIN)
        response = self.client.post(
            reverse("manage_brand_delete", args=[self.brand.pk]), follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "cannot be deleted")
        self.assertTrue(Brand.objects.filter(pk=self.brand.pk).exists())

    def test_privileged_can_create_brand_and_admin_deletes_it(self):
        """Staff add a brand; only the administrator removes it."""
        self.login_as(User.Role.PRIVILEGED)
        self.client.post(reverse("manage_brand_create"), {"name": "Tofu", "slug": ""})
        brand = Brand.objects.get(slug="tofu")

        self.login_as(User.Role.ADMIN)
        self.client.post(reverse("manage_brand_delete", args=[brand.pk]))
        self.assertFalse(Brand.objects.filter(pk=brand.pk).exists())


class UserManagementTests(BackofficeTestCase):
    """Adding, editing and deleting accounts, with the lock-out guards."""

    def setUp(self):
        """Log in as an administrator and create a customer to work on."""
        super().setUp()
        self.admin = self.login_as(User.Role.ADMIN)
        self.target = User.objects.create_user(
            username="target", email="target@example.com"
        )

    def edit_data(self, account, **changes):
        """What the edit page posts for an account, with some values changed.

        A checkbox that is off is not posted at all, so is_active=False is
        sent by leaving the key out.
        """
        data = {
            "email": account.email,
            "first_name": account.first_name,
            "last_name": account.last_name,
            "role": account.role,
            "is_active": "on",
        }
        data.update(changes)
        if data["is_active"] is False:
            del data["is_active"]
        return data

    def edit(self, account, **changes):
        """Post the edit page of an account."""
        return self.client.post(
            reverse("manage_user_update", args=[account.pk]),
            self.edit_data(account, **changes),
        )

    # --- Adding ---------------------------------------------------------------

    def create_data(self, **changes):
        """What the add page posts for a valid new account."""
        data = {
            "username": "newbie",
            "email": "newbie@example.com",
            "first_name": "New",
            "last_name": "Person",
            "role": User.Role.PRIVILEGED,
            "password1": "keyboard-Tofu-42",
            "password2": "keyboard-Tofu-42",
        }
        data.update(changes)
        return data

    def test_admin_creates_user(self):
        """A valid form opens an account with the chosen role and password."""
        response = self.client.post(reverse("manage_user_create"), self.create_data())
        self.assertRedirects(response, reverse("manage_user_list"))
        account = User.objects.get(username="newbie")
        self.assertEqual(account.role, User.Role.PRIVILEGED)
        self.assertEqual(account.email, "newbie@example.com")
        self.assertTrue(account.check_password("keyboard-Tofu-42"))
        self.assertFalse(account.is_superuser)

    def test_create_refuses_bad_input(self):
        """Weak or mismatched passwords, taken names and emails are refused."""
        cases = {
            "weak password": {"password1": "123", "password2": "123"},
            "mismatch": {"password2": "something-Else-99"},
            "taken username": {"username": "target"},
            "taken email": {"email": "TARGET@example.com"},
            "no email": {"email": ""},
        }
        for name, changes in cases.items():
            with self.subTest(name):
                response = self.client.post(
                    reverse("manage_user_create"), self.create_data(**changes)
                )
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_create_ignores_superuser_flags(self):
        """Posting is_superuser or is_staff does not give them."""
        self.client.post(
            reverse("manage_user_create"),
            self.create_data(is_superuser="on", is_staff="on"),
        )
        account = User.objects.get(username="newbie")
        self.assertFalse(account.is_superuser)
        self.assertFalse(account.is_staff)

    # --- Editing --------------------------------------------------------------

    def test_admin_edits_user(self):
        """Email, name, role and active flag are all saved."""
        response = self.edit(
            self.target,
            email="moved@example.com",
            first_name="Tara",
            last_name="Get",
            role=User.Role.PRIVILEGED,
            is_active=False,
        )
        self.assertRedirects(response, reverse("manage_user_list"))
        self.target.refresh_from_db()
        self.assertEqual(self.target.email, "moved@example.com")
        self.assertEqual(self.target.get_full_name(), "Tara Get")
        self.assertEqual(self.target.role, User.Role.PRIVILEGED)
        self.assertFalse(self.target.is_active)

    def test_edit_form_fields_exclude_password(self):
        """The password and Django's own flags cannot be posted through it."""
        self.assertEqual(
            list(UserEditForm.base_fields),
            ["email", "first_name", "last_name", "role", "is_active"],
        )
        old_password = self.target.password
        self.edit(
            self.target,
            is_superuser="on",
            is_staff="on",
            password="hacked",
            username="renamed",
        )
        self.target.refresh_from_db()
        self.assertFalse(self.target.is_superuser)
        self.assertFalse(self.target.is_staff)
        self.assertEqual(self.target.password, old_password)
        self.assertEqual(self.target.username, "target")

    def test_edit_refuses_email_of_another_account(self):
        """Two accounts may not share an email, whatever the letter case."""
        User.objects.create_user(username="other", email="other@example.com")
        response = self.edit(self.target, email="OTHER@example.com")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")
        self.target.refresh_from_db()
        self.assertEqual(self.target.email, "target@example.com")

    def test_edit_keeps_own_email(self):
        """Saving an account with its own email is not a clash."""
        response = self.edit(self.target, first_name="Same")
        self.assertRedirects(response, reverse("manage_user_list"))

    def test_admin_cannot_demote_own_account(self):
        """Changing your own role is refused, so you cannot lock yourself out."""
        response = self.edit(self.admin, role=User.Role.USER)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "your own role")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, User.Role.ADMIN)

    def test_admin_cannot_deactivate_own_account(self):
        """Switching yourself off is refused."""
        response = self.edit(self.admin, is_active=False)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "deactivate your own account")
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_admin_may_edit_own_name(self):
        """The guards stop only role and active changes on your own account."""
        response = self.edit(self.admin, first_name="Boss")
        self.assertRedirects(response, reverse("manage_user_list"))
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.first_name, "Boss")

    def test_admin_cannot_delete_own_account(self):
        """Deleting your own account is refused with a message."""
        response = self.client.post(
            reverse("manage_user_delete", args=[self.admin.pk]), follow=True
        )
        self.assertContains(response, "your own account")
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())

    def test_last_administrator_is_recognised(self):
        """The only active administrator counts as the last one."""
        self.assertTrue(is_last_administrator(self.admin))
        User.objects.create_user(username="second", role=User.Role.ADMIN)
        self.assertFalse(is_last_administrator(self.admin))

    def test_switched_off_administrator_does_not_count(self):
        """An administrator who cannot log in is no help against a lock-out."""
        User.objects.create_user(
            username="gone", role=User.Role.ADMIN, is_active=False
        )
        self.assertTrue(is_last_administrator(self.admin))

    def test_last_administrator_cannot_be_demoted_or_deactivated(self):
        """The form refuses to take the role or the login from the only administrator.

        Through the pages this can only happen when two administrators act
        at the same moment, so the form is tested directly: the person
        acting here has just been switched off.
        """
        acting = User.objects.create_user(
            username="gone", role=User.Role.ADMIN, is_active=False
        )
        for changes in ({"role": User.Role.USER}, {"is_active": False}):
            with self.subTest(changes):
                # A form copies the posted values onto its instance even
                # when they are refused, so each round needs a fresh copy.
                self.admin.refresh_from_db()
                form = UserEditForm(
                    self.edit_data(self.admin, **changes),
                    instance=self.admin,
                    acting_user=acting,
                )
                self.assertFalse(form.is_valid())
                self.assertIn("last administrator", str(form.non_field_errors()))

    def test_other_administrator_can_be_demoted_and_deleted(self):
        """With two administrators, one may demote and delete the other."""
        second = User.objects.create_user(username="second", role=User.Role.ADMIN)
        self.edit(second, role=User.Role.USER)
        second.refresh_from_db()
        self.assertEqual(second.role, User.Role.USER)
        self.client.post(reverse("manage_user_delete", args=[second.pk]))
        self.assertFalse(User.objects.filter(pk=second.pk).exists())

    def test_admin_deletes_user_after_confirming(self):
        """GET shows the question and deletes nothing; POST deletes."""
        delete_url = reverse("manage_user_delete", args=[self.target.pk])
        self.client.get(delete_url)
        self.assertTrue(User.objects.filter(pk=self.target.pk).exists())
        self.client.post(delete_url)
        self.assertFalse(User.objects.filter(pk=self.target.pk).exists())

    def test_user_list_is_paginated(self):
        """A long list of accounts is split into pages."""
        for number in range(30):
            User.objects.create_user(username=f"customer-{number}")
        response = self.client.get(reverse("manage_user_list"))
        self.assertTrue(response.context["is_paginated"])
