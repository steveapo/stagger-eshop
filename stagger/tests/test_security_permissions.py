"""Who may open which page: one table for every URL of the site.

ROUTES below lists every named URL once, with the answer each kind of
visitor must get. The four visitors are always in this order:

    anonymous, user, privileged, admin

and an answer is one of:

    200     the page (or the JSON) is served
    302     the request worked and redirects somewhere that is not the login
    LOGIN   redirect to the login page
    401     JSON "log in first" (the endpoints called by JavaScript)
    403     logged in, but the role is not allowed
    405     this HTTP method is not accepted here

test_every_url_is_in_the_table fails as soon as somebody adds a URL without
adding a line here, so a new page cannot go live without its access rule
being written down and checked.
"""

import json
from dataclasses import dataclass
from typing import Callable

from django.test import Client, TestCase, override_settings
from django.urls import URLResolver, get_resolver, reverse

from accounts.models import User
from catalog.models import Brand, Category, Product
from engagement.models import Rating
from orders.models import Order
from orders.services import set_quantity
from orders.tests.test_checkout import CHECKOUT_FORM

LOGIN = "login"
PASSWORD = "correct-horse-battery-9"
ROLES = [None, User.Role.USER, User.Role.PRIVILEGED, User.Role.ADMIN]

# The answers that repeat, named so the table reads like a sentence.
EVERYONE = (200, 200, 200, 200)
MEMBERS = (LOGIN, 200, 200, 200)  # any logged-in account
STAFF = (LOGIN, 403, 200, 200)  # privileged and administrators
ADMINS = (LOGIN, 403, 403, 200)  # administrators only
MEMBERS_SAVE = (LOGIN, 302, 302, 302)
STAFF_SAVE = (LOGIN, 403, 302, 302)
ADMINS_SAVE = (LOGIN, 403, 403, 302)
NO_GET = (405, 405, 405, 405)
JSON_MEMBERS = (401, 200, 200, 200)
# The cart and the orders: customers only. Staff and administrators run
# the shop and cannot order (User.can_shop). The login and role checks
# come before the method check, so a GET to a POST-only route gives the
# login page or 403 first, and 405 only to a customer.
SHOPPERS = (LOGIN, 200, 403, 403)
SHOPPERS_SAVE = (LOGIN, 302, 403, 403)
SHOPPERS_NO_GET = (LOGIN, 405, 403, 403)

# Namespaces that are not ours and are reviewed apart from this table.
# "admin" is Django's own admin site; see DjangoAdminGateTests below.
SKIPPED_NAMESPACES = {"admin"}


def nothing(case, user):
    """For a URL without parameters, or a POST without a body."""
    return {}


@dataclass
class Route:
    """One line of the table: the expected answers for one URL name."""

    get: tuple
    post: tuple | None = None  # None: the view changes nothing on POST
    # Both receive the test case and the visitor (None when anonymous).
    args: Callable = nothing  # the parameters of the URL, e.g. {"slug": ...}
    data: Callable = nothing  # the body of the POST
    as_json: bool = False  # send the body as JSON instead of a form


def product_slug(case, user):
    """The shop's one visible product."""
    return {"slug": case.product.slug}


def name_for(user):
    """A short text that differs per visitor, to keep unique fields unique."""
    return user.role if user else "anonymous"


def product_form(case, user):
    """A valid product form, including the bookkeeping of the gallery rows."""
    return {
        "name": f"Board {name_for(user)}",
        "slug": f"board-{name_for(user)}",
        "price": "99.00",
        "stock": "1",
        "brand": case.brand.pk,
        "category": case.category.pk,
        "is_active": "on",
        "images-TOTAL_FORMS": "0",
        "images-INITIAL_FORMS": "0",
    }


def named_form(case, user):
    """A valid brand or category form."""
    return {"name": f"Name {name_for(user)}", "slug": f"name-{name_for(user)}"}


ROUTES = {
    # --- catalogue: open to everybody -------------------------------------
    "home": Route(get=EVERYONE),
    "product_list": Route(get=EVERYONE),
    "category": Route(get=EVERYONE, args=lambda c, u: {"slug": c.category.slug}),
    "product_detail": Route(get=EVERYONE, args=product_slug),
    # --- accounts ---------------------------------------------------------
    "register": Route(
        get=EVERYONE,
        post=(302, 302, 302, 302),
        data=lambda c, u: {
            "username": f"new-{name_for(u)}",
            "email": f"new-{name_for(u)}@example.com",
            "first_name": "New",
            "last_name": "Person",
            "password1": PASSWORD,
            "password2": PASSWORD,
        },
    ),
    # Logging in is checked in accounts/tests; here only that the page opens.
    "login": Route(get=EVERYONE),
    "logout": Route(get=NO_GET, post=(302, 302, 302, 302)),
    "profile": Route(
        get=MEMBERS,
        post=MEMBERS_SAVE,
        data=lambda c, u: {"email": f"{name_for(u)}@example.com"},
    ),
    "password_change": Route(
        get=MEMBERS,
        post=MEMBERS_SAVE,
        data=lambda c, u: {
            "old_password": PASSWORD,
            "new_password1": PASSWORD + "-new",
            "new_password2": PASSWORD + "-new",
        },
    ),
    "settings": Route(get=MEMBERS),
    "dashboard": Route(get=MEMBERS),
    # --- cart and orders --------------------------------------------------
    "cart": Route(get=SHOPPERS),
    "cart_add": Route(
        get=SHOPPERS_NO_GET,
        post=SHOPPERS_SAVE,
        args=product_slug,
        data=lambda c, u: {"quantity": "1"},
    ),
    "cart_update": Route(
        get=SHOPPERS_NO_GET,
        post=SHOPPERS_SAVE,
        args=product_slug,
        data=lambda c, u: {"quantity": "2"},
    ),
    "checkout": Route(
        get=SHOPPERS,
        post=SHOPPERS_SAVE,
        data=lambda c, u: CHECKOUT_FORM,
    ),
    "order_list": Route(get=SHOPPERS),
    # Each visitor opens an order of their own; other people's orders are
    # covered in orders/tests/test_security.py.
    "order_detail": Route(get=SHOPPERS, args=lambda c, u: {"pk": c.order_of(u).pk}),
    "order_confirmation": Route(get=SHOPPERS, args=lambda c, u: {"pk": c.order_of(u).pk}),
    # The address fields of the checkout form; the card fields are ignored.
    "order_edit": Route(
        get=SHOPPERS,
        post=SHOPPERS_SAVE,
        args=lambda c, u: {"pk": c.order_of(u).pk},
        data=lambda c, u: CHECKOUT_FORM,
    ),
    "order_cancel": Route(
        get=SHOPPERS, post=SHOPPERS_SAVE, args=lambda c, u: {"pk": c.order_of(u).pk}
    ),
    # --- JSON endpoints called by the product page ------------------------
    "rate_product": Route(
        get=NO_GET,
        post=JSON_MEMBERS,
        args=product_slug,
        data=lambda c, u: {"stars": 4},
        as_json=True,
    ),
    "toggle_wishlist": Route(get=NO_GET, post=JSON_MEMBERS, args=product_slug),
    # --- /manage/: staff edit, only administrators delete -----------------
    "manage_home": Route(get=STAFF),
    "manage_product_list": Route(get=STAFF),
    "manage_product_create": Route(get=STAFF, post=STAFF_SAVE, data=product_form),
    "manage_product_update": Route(
        get=STAFF,
        post=STAFF_SAVE,
        args=lambda c, u: {"pk": c.product.pk},
        data=lambda c, u: {**product_form(c, u), "slug": c.product.slug},
    ),
    "manage_product_delete": Route(
        get=ADMINS, post=ADMINS_SAVE, args=lambda c, u: {"pk": c.spare_product().pk}
    ),
    "manage_category_list": Route(get=STAFF),
    "manage_category_create": Route(get=STAFF, post=STAFF_SAVE, data=named_form),
    "manage_category_update": Route(
        get=STAFF,
        post=STAFF_SAVE,
        args=lambda c, u: {"pk": c.category.pk},
        data=lambda c, u: {"name": "Keyboards", "slug": c.category.slug},
    ),
    "manage_category_delete": Route(
        get=ADMINS, post=ADMINS_SAVE, args=lambda c, u: {"pk": c.spare_category().pk}
    ),
    "manage_brand_list": Route(get=STAFF),
    "manage_brand_create": Route(get=STAFF, post=STAFF_SAVE, data=named_form),
    "manage_brand_update": Route(
        get=STAFF,
        post=STAFF_SAVE,
        args=lambda c, u: {"pk": c.brand.pk},
        data=lambda c, u: {"name": "Keyforge", "slug": c.brand.slug},
    ),
    "manage_brand_delete": Route(
        get=ADMINS, post=ADMINS_SAVE, args=lambda c, u: {"pk": c.spare_brand().pk}
    ),
    # --- /manage/users/: administrators only ------------------------------
    "manage_user_list": Route(get=ADMINS),
    "manage_user_create": Route(
        get=ADMINS,
        post=ADMINS_SAVE,
        data=lambda c, u: {
            "username": f"made-by-{name_for(u)}",
            "email": f"made-by-{name_for(u)}@example.com",
            "role": User.Role.USER,
            "password1": PASSWORD,
            "password2": PASSWORD,
        },
    ),
    "manage_user_update": Route(
        get=ADMINS,
        post=ADMINS_SAVE,
        args=lambda c, u: {"pk": c.spare_user().pk},
        data=lambda c, u: {"role": User.Role.PRIVILEGED, "is_active": "on"},
    ),
    "manage_user_delete": Route(
        get=ADMINS, post=ADMINS_SAVE, args=lambda c, u: {"pk": c.spare_user().pk}
    ),
    # --- /manage/reviews/: privileged users and administrators -----------
    "manage_review_list": Route(get=STAFF),
    "manage_review_delete": Route(
        get=STAFF,
        post=STAFF_SAVE,
        args=lambda c, u: {
            "pk": Rating.objects.create(
                user=c.spare_user(), product=c.product, stars=4
            ).pk
        },
    ),
    # --- analytics: administrators only -----------------------------------
    "analytics_dashboard": Route(get=ADMINS),
    "analytics_stats": Route(get=ADMINS),
}


def url_names(patterns, prefix=""):
    """List the name of every route under `patterns`, walking into include().

    A route without a name is listed too, as "<unnamed ...>": it cannot be
    in ROUTES, so it makes the completeness test fail and gets noticed.
    """
    names = []
    for pattern in patterns:
        if isinstance(pattern, URLResolver):  # an include(...)
            if pattern.namespace in SKIPPED_NAMESPACES:
                continue
            inner = prefix + (f"{pattern.namespace}:" if pattern.namespace else "")
            names += url_names(pattern.url_patterns, inner)
        else:
            names.append(prefix + (pattern.name or f"<unnamed {pattern.pattern}>"))
    return names


@override_settings(SECURE_SSL_REDIRECT=False)
class RouteTestCase(TestCase):
    """Shared setup for tests that walk ROUTES; holds no test of its own.

    The CSRF tests (test_security_csrf.py) build on it too, so a URL added
    to the table is checked there without any extra work.
    """

    @classmethod
    def setUpTestData(cls):
        """One product to look at and one account per role."""
        cls.brand = Brand.objects.create(name="Keyforge", slug="keyforge")
        cls.category = Category.objects.create(name="Keyboards", slug="keyboards")
        cls.product = Product.objects.create(
            name="Alto 65",
            slug="alto-65",
            price="129.90",
            stock=1000,
            brand=cls.brand,
            category=cls.category,
        )
        cls.users = {
            role: User.objects.create_user(
                username=f"{role}-person", password=PASSWORD, role=role
            )
            for role in ROLES
            if role
        }
        cls.counter = 0

    # --- things a route may ask for ---------------------------------------

    def next_number(self):
        """A new number on every call, for unique names and slugs."""
        type(self).counter += 1
        return self.counter

    def order_of(self, user):
        """An order owned by this visitor (by nobody for an anonymous one)."""
        return Order.objects.create(
            user=user, total="10.00", shipping_name="A B", shipping_address="1 Street"
        )

    def spare_product(self):
        """A product nobody needs, so a delete does not disturb other rows."""
        n = self.next_number()
        return Product.objects.create(
            name=f"Spare {n}",
            slug=f"spare-{n}",
            price="1.00",
            brand=self.brand,
            category=self.category,
        )

    def spare_category(self):
        """A category without products (one with products cannot be deleted)."""
        n = self.next_number()
        return Category.objects.create(name=f"Spare {n}", slug=f"spare-{n}")

    def spare_brand(self):
        """A brand without products."""
        n = self.next_number()
        return Brand.objects.create(name=f"Spare {n}", slug=f"spare-{n}")

    def spare_user(self):
        """A customer account an administrator may edit or delete."""
        return User.objects.create_user(username=f"spare-{self.next_number()}")

    def ask(self, name, route, role, method, enforce_csrf_checks=False):
        """Send one request as one visitor and return the response.

        The test client normally skips the CSRF check; enforce_csrf_checks
        switches it on, as it is for a real browser.
        """
        user = self.users.get(role)
        # A new client per request: no cookie is left over from the last one.
        client = Client(enforce_csrf_checks=enforce_csrf_checks)
        if user:
            # Read the account again: an earlier row changed its password,
            # and a login made from the old copy would not be accepted.
            user.refresh_from_db()
            client.force_login(user)
            # The checkout page needs something in the cart to show its form.
            set_quantity(user, self.product, 1)
        url = reverse(name, kwargs=route.args(self, user))
        if method == "GET":
            return client.get(url)
        data = route.data(self, user)
        if route.as_json:
            return client.post(url, json.dumps(data), content_type="application/json")
        return client.post(url, data)


class PermissionMatrixTests(RouteTestCase):
    """Walks ROUTES and asks every URL as every kind of visitor."""

    def assert_answer(self, response, expected):
        """Compare a response with one cell of the table."""
        login_url = reverse("login")
        if expected == LOGIN:
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response["Location"].startswith(login_url))
        else:
            self.assertEqual(response.status_code, expected)
            if expected == 302:
                # A redirect that is not a refusal in disguise.
                self.assertFalse(response["Location"].startswith(login_url))

    def test_every_url_is_in_the_table(self):
        """Attack: a page added later that nobody checked for access rules.

        Every URL name the site answers to must have a line in ROUTES, and
        ROUTES must not list names that no longer exist.
        """
        self.assertEqual(
            sorted(url_names(get_resolver().url_patterns)), sorted(ROUTES)
        )

    def test_every_url_answers_each_role_as_listed(self):
        """Attack: opening or posting to a page your role should not reach.

        Covers the anonymous visitor typing an address directly, a customer
        trying the staff pages, and a privileged user trying the pages kept
        for administrators (deletes, user management, analytics).
        """
        for name, route in ROUTES.items():
            for method, answers in (("GET", route.get), ("POST", route.post)):
                if answers is None:
                    continue
                for role, expected in zip(ROLES, answers):
                    with self.subTest(url=name, method=method, role=role or "anonymous"):
                        response = self.ask(name, route, role, method)
                        self.assert_answer(response, expected)

    def test_refused_post_changes_nothing(self):
        """Attack: a refused request that still did its work before the 403.

        A customer posts a valid "delete product" and a valid "make me
        administrator" form. Both must be refused and leave the data as it was.
        """
        customer = self.users[User.Role.USER]
        self.client.force_login(customer)
        self.client.post(reverse("manage_product_delete", args=[self.product.pk]))
        self.client.post(
            reverse("manage_user_update", args=[customer.pk]),
            {"role": User.Role.ADMIN},
        )
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
        customer.refresh_from_db()
        self.assertEqual(customer.role, User.Role.USER)


@override_settings(SECURE_SSL_REDIRECT=False)
class DjangoAdminGateTests(TestCase):
    """Django's built-in /admin/ site, which has its own gate.

    It is left out of ROUTES because it is not our code and has dozens of
    URLs. It asks for Django's is_staff flag and for the shop's
    administrator role, both together (see stagger/admin.py).
    """

    def test_staff_flag_and_administrator_role_together_get_in(self):
        """The one combination that opens /admin/: is_staff plus the role."""
        owner = User.objects.create_user(
            username="owner", role=User.Role.ADMIN, is_staff=True, is_superuser=True
        )
        self.client.force_login(owner)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_anonymous_and_shop_roles_are_sent_to_the_admin_login(self):
        """Attack: a shop account of any role typing /admin/ in the address bar.

        Without is_staff nobody gets in: not the anonymous visitor, and not
        even the shop's own administrator role.
        """
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        for role in (User.Role.USER, User.Role.PRIVILEGED, User.Role.ADMIN):
            with self.subTest(role=role):
                user = User.objects.create_user(username=f"{role}-person", role=role)
                self.client.force_login(user)
                response = self.client.get("/admin/")
                self.assertEqual(response.status_code, 302)
                self.assertIn("/admin/login/", response["Location"])
