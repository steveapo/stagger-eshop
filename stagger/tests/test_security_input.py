"""Hostile input: whatever a visitor types, no page breaks and no page runs it.

Three attacks are behind most of these tests:

- XSS (cross-site scripting): text such as <script>...</script> is stored or
  put in a link, and later shown to somebody else as part of a page. The
  defence is escaping: Django's templates turn < into &lt; so the browser
  shows the text instead of running it.
- SQL injection: text such as ' OR '1'='1 changes the meaning of a database
  query. The defence is that only the ORM builds queries; it sends the text
  to the database apart from the SQL.
- Crashing the page (a 500 answer) with input the code did not expect:
  very long text, a null byte, a number that is not a number.

Every request below is sent with a client that turns a crash into a 500
answer instead of stopping the test, so "never a 500" is checked directly.
"""

import json
import unittest
from urllib.parse import urlencode

from django.http import QueryDict
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils.html import escape

from accounts.models import User
from catalog.filters import apply_filters
from catalog.models import Brand, Category, Product
from catalog.tests.test_models import make_product
from engagement.models import Rating
from orders.models import Order
from orders.services import add_to_cart

PASSWORD = "correct-horse-battery-9"

SCRIPT = "<script>alert(1)</script>"
# What the attacker types, by the name of the trick.
PAYLOADS = {
    "script tag": SCRIPT,
    "break out of an attribute": '"><img src=x onerror=alert(1)>',
    "break out of a textarea": "</textarea><script>alert(2)</script>",
    "break out with a single quote": "'><svg onload=alert(3)>",
    "sql: always true": "' OR '1'='1' --",
    "sql: second statement": "'; DROP TABLE catalog_product; --",
    "template code": "{{ 7|add:7 }}{% debug %}",
    "very long text": "A" * 50_000,
    "null byte": "key\x00board",
}
# The payloads that hold HTML: these exact characters must never be in a page.
HTML_PAYLOADS = [text for text in PAYLOADS.values() if "<" in text]


@override_settings(SECURE_SSL_REDIRECT=False)
class HostileInputTestCase(TestCase):
    """Shared helpers: a client that reports crashes as 500, and the checks."""

    def setUp(self):
        """One visible product and a client that does not hide a server error."""
        self.product = make_product(stock=1000)
        # Without this flag the test client re-raises the view's exception.
        self.client = Client(raise_request_exception=False)

    def login_as(self, role):
        """Create an account with the given role and log the client in."""
        user = User.objects.create_user(username=f"{role}-person", role=role)
        self.client.force_login(user)
        return user

    def assert_safe(self, response):
        """The page did not crash and holds none of the HTML payloads as HTML."""
        self.assertLess(response.status_code, 500)
        page = response.content.decode()
        for payload in HTML_PAYLOADS:
            self.assertNotIn(payload, page)


class SearchAndFilterTests(HostileInputTestCase):
    """The product list: everything in its address comes from the visitor."""

    PARAMS = [
        "q", "brand", "min_price", "max_price", "colour", "layout",
        "switch_type", "in_stock", "min_rating", "sort", "page",
    ]

    def test_no_filter_value_breaks_the_page(self):
        """Attack: every payload in every filter of /products/, one at a time.

        The answer is the page (or 404 for a page number that is not one),
        never a 500, and no payload comes back as live HTML.
        """
        for param in self.PARAMS:
            for trick, payload in PAYLOADS.items():
                with self.subTest(param=param, trick=trick):
                    response = self.client.get(reverse("product_list"), {param: payload})
                    self.assert_safe(response)
                    self.assertIn(response.status_code, (200, 404))

    def test_all_filters_at_once_and_repeated(self):
        """Attack: all filters hostile together, and the same filter many times."""
        everything = {param: [SCRIPT, "' OR 1=1 --"] * 20 for param in self.PARAMS}
        del everything["page"]
        self.assert_safe(self.client.get(reverse("product_list"), everything))

    def test_search_text_comes_back_escaped(self):
        """Attack: reflected XSS, a link to our search page with a script in it.

        The page repeats the search text twice (in the box and in "found
        for ..."). It must be there as harmless text: &lt;script&gt;.
        """
        response = self.client.get(reverse("product_list"), {"q": SCRIPT})
        self.assertContains(response, escape(SCRIPT))
        self.assertNotContains(response, SCRIPT)

    def test_template_code_in_search_is_shown_not_run(self):
        """Attack: template injection, hoping {{ ... }} in the input is evaluated.

        The text is printed as typed; "14" (7 + 7) is not computed.
        """
        response = self.client.get(reverse("product_list"), {"q": "{{ 7|add:7 }}"})
        self.assertContains(response, "{{ 7|add:7 }}")

    def test_sql_fragments_are_only_compared_as_text(self):
        """Attack: SQL injection through the search box and the colour filter.

        "' OR '1'='1" would list every product if it reached the SQL; it
        must match nothing. After the DROP TABLE attempt the table is still
        there with its product.
        """
        for param in ("q", "colour"):
            for trick in ("sql: always true", "sql: second statement"):
                with self.subTest(param=param, trick=trick):
                    response = self.client.get(
                        reverse("product_list"), {param: PAYLOADS[trick]}
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.context["paginator"].count, 0)
        self.assertEqual(Product.objects.count(), 1)

    def test_hostile_category_and_product_addresses_are_not_found(self):
        """Attack: payloads typed into the path itself, /products/<here>/.

        A slug accepts letters, digits, - and _ only, so these are 404,
        and the 404 page does not repeat the address.
        """
        for payload in (SCRIPT, "' OR '1'='1", "../../etc/passwd", "a" * 5000):
            for prefix in ("/products/", "/category/"):
                with self.subTest(path=prefix, payload=payload[:20]):
                    response = self.client.get(f"{prefix}{payload}/")
                    self.assertEqual(response.status_code, 404)
                    self.assert_safe(response)

    def test_analytics_filters_survive_hostile_values(self):
        """Attack: the same payloads in the administrator dashboard's filters."""
        self.login_as(User.Role.ADMIN)
        for name in ("analytics_dashboard", "analytics_stats"):
            for trick, payload in PAYLOADS.items():
                with self.subTest(page=name, trick=trick):
                    response = self.client.get(
                        reverse(name), {"from": payload, "to": payload, "category": payload}
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assert_safe(response)

    @unittest.expectedFailure  # catalog/filters.py passes a null byte on to the database (backend)
    def test_null_byte_never_reaches_the_database(self):
        """Attack: /products/?q=%00, a null byte in the search text.

        Expected to fail today. SQLite (used by the tests) accepts the
        byte, but PostgreSQL on the live site refuses any text holding it
        (see the next test), and the visitor would get a 500. The filters
        should drop the byte before building the query.
        """
        products = apply_filters(
            Product.objects.all(), QueryDict("q=key%00board&colour=re%00d")
        )
        _sql, values = products.query.sql_with_params()
        self.assertFalse([value for value in values if "\x00" in str(value)])

    def test_postgresql_driver_refuses_a_null_byte(self):
        """Why the test above matters: the live database's driver raises an error.

        Checked on the driver alone, without any connection.
        """
        from psycopg import DataError
        from psycopg.adapt import PyFormat, Transformer

        with self.assertRaises(DataError):
            Transformer().get_dumper("a\x00b", PyFormat.AUTO).dump("a\x00b")


class ReviewTextTests(HostileInputTestCase):
    """The rating endpoint: JSON in, and the review shown again on the page."""

    def rate(self, body):
        """POST raw text as the JSON body of a rating."""
        return self.client.post(
            reverse("rate_product", args=[self.product.slug]),
            body,
            content_type="application/json",
        )

    def test_hostile_review_is_stored_as_text_and_shown_escaped(self):
        """Attack: stored XSS, a script saved as a review.

        The product page puts the visitor's review inside a <textarea>; the
        "break out of a textarea" payload aims exactly there. Each payload
        is saved as plain text and comes back escaped.
        """
        user = self.login_as(User.Role.USER)
        for trick, payload in PAYLOADS.items():
            if len(payload) > 2000 or "\x00" in payload:
                continue  # covered by the two tests below
            with self.subTest(trick=trick):
                response = self.rate(json.dumps({"stars": 5, "review": payload}))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(Rating.objects.get(user=user).review, payload)
                page = self.client.get(reverse("product_detail", args=[self.product.slug]))
                self.assert_safe(page)
                self.assertContains(page, escape(payload))
                self.assert_safe(self.client.get(reverse("dashboard")))

    def test_oversized_and_wrong_typed_bodies_are_refused(self):
        """Attack: bodies the endpoint does not expect, to make it crash.

        Each one gets a 400 with a JSON error, never a 500, and saves nothing.
        """
        self.login_as(User.Role.USER)
        bodies = {
            "review too long": json.dumps({"stars": 5, "review": "A" * 50_000}),
            "review is a list": json.dumps({"stars": 5, "review": ["<script>"]}),
            "stars is text": json.dumps({"stars": "5; DROP TABLE"}),
            "stars is huge": '{"stars": 1e999}',
            "stars is true": '{"stars": true}',
            "not json": "<script>alert(1)</script>",
            "not text": b"\xff\xfe\x00",
            "empty": "",
            "a list": "[1, 2, 3]",
            "null": "null",
        }
        for name, body in bodies.items():
            with self.subTest(body=name):
                response = self.rate(body)
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json())
        self.assertFalse(Rating.objects.exists())

    @unittest.expectedFailure  # engagement/views.py saves a review holding a null byte (backend)
    def test_null_byte_in_review_is_refused(self):
        """Attack: a review with a null byte, written in JSON as \\u0000.

        Expected to fail today: the view accepts it. On SQLite it is saved;
        on PostgreSQL the save raises an error and the answer is a 500.
        """
        self.login_as(User.Role.USER)
        response = self.rate(json.dumps({"stars": 5, "review": "nice\x00board"}))
        self.assertEqual(response.status_code, 400)

    @unittest.expectedFailure  # engagement/views.py catches ValueError only (backend)
    def test_deeply_nested_json_is_refused(self):
        """Attack: a body of 100,000 opening brackets.

        Expected to fail today: Python's JSON reader gives up on such
        nesting with RecursionError, which the view does not catch, so a
        logged-in visitor gets a 500 instead of a 400.
        """
        self.login_as(User.Role.USER)
        self.assertEqual(self.rate("[" * 100_000).status_code, 400)


class FormTextTests(HostileInputTestCase):
    """Forms whose text is stored and shown later, to the person or to staff."""

    def test_shipping_fields_are_stored_as_text_and_shown_escaped(self):
        """Attack: stored XSS through the name and address of an order.

        These fields are shown on the order page, to the customer today and
        possibly to staff later. Text that fits is saved and shown escaped;
        text that is too long or holds a null byte is refused by the form.
        """
        user = self.login_as(User.Role.USER)
        for trick, payload in PAYLOADS.items():
            with self.subTest(trick=trick):
                add_to_cart(user, self.product, 1)
                Order.objects.all().delete()
                response = self.client.post(
                    reverse("checkout"),
                    {"shipping_name": payload, "shipping_address": payload},
                    follow=True,
                )
                self.assert_safe(response)
                order = Order.objects.first()
                if trick in ("very long text", "null byte"):
                    self.assertIsNone(order)
                else:
                    self.assertEqual(order.shipping_address, payload)
                    self.assertContains(response, escape(payload))
                    self.assert_safe(self.client.get(reverse("order_list")))

    def test_profile_fields_are_shown_escaped(self):
        """Attack: stored XSS through the profile (name, phone, address).

        The name is shown in the greeting on the dashboard and, to
        administrators, the account appears on /manage/users/.
        """
        user = self.login_as(User.Role.USER)
        for trick, payload in PAYLOADS.items():
            with self.subTest(trick=trick):
                response = self.client.post(
                    reverse("profile"),
                    {
                        "email": "person@example.com",
                        "first_name": payload,
                        "last_name": payload,
                        "phone": payload,
                        "address_line": payload,
                        "city": payload,
                        "postcode": payload,
                    },
                    follow=True,
                )
                self.assert_safe(response)
                self.assert_safe(self.client.get(reverse("dashboard")))
                self.assert_safe(self.client.get(reverse("checkout")))
        # The fields are still there to be read: no payload emptied the account.
        user.refresh_from_db()
        self.assertEqual(user.email, "person@example.com")

    def test_hostile_usernames_are_refused_at_sign_up(self):
        """Attack: registering a username that is itself a script or SQL.

        A username may hold letters, digits and @ . + - _ only, so every
        payload is refused and no account is made. A hostile first name is
        allowed (it is just text) and is greeted escaped on the dashboard.
        """
        form = {
            "email": "new@example.com",
            "first_name": "New",
            "last_name": "Person",
            "password1": PASSWORD,
            "password2": PASSWORD,
        }
        for trick, payload in PAYLOADS.items():
            with self.subTest(trick=trick):
                response = self.client.post(
                    reverse("register"), {**form, "username": payload}
                )
                self.assertEqual(response.status_code, 200)
                self.assert_safe(response)
        self.assertFalse(User.objects.exists())

        response = self.client.post(
            reverse("register"),
            {**form, "username": "newperson", "first_name": SCRIPT},
            follow=True,
        )
        self.assertContains(response, escape(SCRIPT))
        self.assert_safe(response)

    def test_manage_forms_store_text_and_every_list_escapes_it(self):
        """Attack: stored XSS by a staff account, aimed at customers and administrators.

        A privileged user saves brands, categories and products whose names
        (and description, colour) are payloads. Then every page that shows
        those names is opened: the shop for customers, the /manage/ lists
        and the delete confirmation for the administrator.
        """
        self.login_as(User.Role.PRIVILEGED)
        brand, category = self.product.brand, self.product.category
        number = 0
        for trick, payload in PAYLOADS.items():
            number += 1
            with self.subTest(trick=trick):
                for name in ("manage_brand_create", "manage_category_create"):
                    response = self.client.post(
                        reverse(name),
                        {"name": payload, "slug": f"hostile-{number}"},
                        follow=True,
                    )
                    self.assert_safe(response)
                response = self.client.post(
                    reverse("manage_product_create"),
                    {
                        "name": payload,
                        "slug": f"hostile-{number}",
                        "description": payload,
                        "colour": payload[:50],
                        "price": "10.00",
                        "stock": "1",
                        "brand": brand.pk,
                        "category": category.pk,
                        "is_active": "on",
                        "images-TOTAL_FORMS": "0",
                        "images-INITIAL_FORMS": "0",
                    },
                    follow=True,
                )
                self.assert_safe(response)
        # Something hostile really was saved, or the checks below prove nothing.
        self.assertTrue(Brand.objects.filter(name=SCRIPT).exists())
        self.assertTrue(Category.objects.filter(name=SCRIPT).exists())
        hostile = Product.objects.get(name=SCRIPT)

        self.client.force_login(
            User.objects.create_user(username="owner", role=User.Role.ADMIN)
        )
        pages = [
            reverse("home"),
            reverse("product_list"),
            reverse("product_detail", args=[hostile.slug]),
            reverse("category", args=[Category.objects.get(name=SCRIPT).slug]),
            reverse("manage_product_list"),
            reverse("manage_brand_list"),
            reverse("manage_category_list"),
            reverse("manage_product_update", args=[hostile.pk]),
            reverse("manage_product_delete", args=[hostile.pk]),
            reverse("manage_brand_delete", args=[Brand.objects.get(name=SCRIPT).pk]),
            reverse("analytics_dashboard"),
        ]
        for url in pages:
            with self.subTest(page=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assert_safe(response)
        self.assertContains(self.client.get(pages[2]), escape(SCRIPT))

    def test_manage_forms_refuse_numbers_that_are_not_numbers(self):
        """Attack: a price or stock chosen to crash the page or corrupt the data.

        Negative, enormous, "not a number" and text values all give the
        form back with an error; nothing is saved.
        """
        self.login_as(User.Role.ADMIN)
        for field, value in [
            ("price", "-5"), ("price", "NaN"), ("price", "Infinity"),
            ("price", "1e999"), ("price", "9" * 400), ("price", SCRIPT),
            ("stock", "-1"), ("stock", "9" * 400), ("stock", "1.5"),
            ("brand", "999999"), ("brand", "' OR 1=1"), ("category", SCRIPT),
            ("layout", SCRIPT), ("slug", SCRIPT), ("slug", "../admin"),
        ]:
            with self.subTest(field=field, value=value[:20]):
                data = {
                    "name": "Bad board",
                    "slug": "bad-board",
                    "price": "10.00",
                    "stock": "1",
                    "brand": self.product.brand.pk,
                    "category": self.product.category.pk,
                    "images-TOTAL_FORMS": "0",
                    "images-INITIAL_FORMS": "0",
                    field: value,
                }
                response = self.client.post(reverse("manage_product_create"), data)
                self.assertEqual(response.status_code, 200)
                self.assert_safe(response)
        self.assertFalse(Product.objects.filter(name="Bad board").exists())

    def test_tampered_formset_bookkeeping_does_not_crash(self):
        """Attack: editing the hidden counters of the gallery rows.

        TOTAL_FORMS says how many picture rows follow. A huge, negative or
        non-numeric value must give an error page at worst, not a 500.
        """
        self.login_as(User.Role.ADMIN)
        for total in ("999999999", "-1", "abc", SCRIPT, ""):
            with self.subTest(total=total):
                response = self.client.post(
                    reverse("manage_product_create"),
                    {
                        "name": "Board",
                        "slug": "board",
                        "price": "10.00",
                        "stock": "1",
                        "brand": self.product.brand.pk,
                        "category": self.product.category.pk,
                        "images-TOTAL_FORMS": total,
                        "images-INITIAL_FORMS": total,
                    },
                )
                self.assert_safe(response)


@override_settings(SECURE_SSL_REDIRECT=False)
class OpenRedirectTests(TestCase):
    """The ?next= address used after login and logout.

    The attack: a link to our real login page with next= pointing at a copy
    of the shop on the attacker's site. The victim logs in on the real page
    and is then sent to the copy, which asks for the password "again".
    """

    OFF_SITE = [
        "https://evil.example/",
        "http://evil.example/accounts/login/",
        "//evil.example/",
        "///evil.example/",
        "/\\evil.example/",
        "\\\\evil.example/",
        "https:evil.example",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://evil.example/",
        " https://evil.example/",
        "https://testserver.evil.example/",
        "https://evil.example/?testserver",
    ]

    def setUp(self):
        """One account to log in with."""
        self.user = User.objects.create_user(username="ann", password=PASSWORD)

    def test_login_refuses_an_off_site_next(self):
        """Attack: next= set to another site, in the form and in the address.

        Each time the visitor ends up on their own dashboard instead.
        """
        credentials = {"username": "ann", "password": PASSWORD}
        for target in self.OFF_SITE:
            with self.subTest(next=target, where="form"):
                response = self.client.post(
                    reverse("login"), {**credentials, "next": target}
                )
                self.assertRedirects(response, reverse("dashboard"))
            with self.subTest(next=target, where="address"):
                response = self.client.post(
                    reverse("login") + "?" + urlencode({"next": target}), credentials
                )
                self.assertRedirects(response, reverse("dashboard"))

    def test_login_follows_a_next_on_this_site(self):
        """The honest case still works: back to the page the visitor asked for."""
        response = self.client.post(
            reverse("login"),
            {"username": "ann", "password": PASSWORD, "next": reverse("cart")},
        )
        self.assertRedirects(response, reverse("cart"))

    def test_login_page_shows_a_hostile_next_escaped(self):
        """Attack: reflected XSS through next=, which the login form repeats.

        The value goes into a hidden input; it must not close the attribute.
        """
        payload = '"><script>alert(1)</script>'
        response = self.client.get(reverse("login"), {"next": payload})
        self.assertNotContains(response, payload)
        self.assertContains(response, escape(payload))

    def test_logout_refuses_an_off_site_next(self):
        """Attack: the same trick on logout, which also accepts next=."""
        for target in self.OFF_SITE:
            with self.subTest(next=target):
                self.client.force_login(self.user)
                response = self.client.post(reverse("logout"), {"next": target})
                self.assertRedirects(response, reverse("home"))

    def test_refused_staff_page_does_not_redirect_off_site(self):
        """Attack: a hostile address inside the path that login will send back to.

        /manage//evil.example is not a page of ours, so nothing redirects
        there: the answer is 404, not a redirect.
        """
        response = self.client.get("/manage//evil.example/")
        self.assertEqual(response.status_code, 404)
