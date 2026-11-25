"""Security tests for the production configuration in stagger/settings.py.

The first class re-runs settings.py with a made-up environment, the way the
live host starts it, and reads the values. The second class sends real
requests and reads the headers and cookies that come back, because a
setting only protects anybody once it shows up in a response.
"""

import unittest

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts.models import User

from .test_settings import PRODUCTION_ENV, load_settings

PASSWORD = "correct-horse-battery-9"
ONE_YEAR = 365 * 24 * 60 * 60


class ProductionSettingsTests(SimpleTestCase):
    """settings.py as the live site loads it: DEBUG not set, a key and a database."""

    @classmethod
    def setUpClass(cls):
        """Load the production settings once; every test only reads them."""
        super().setUpClass()
        cls.production = load_settings(
            {**PRODUCTION_ENV, "ALLOWED_HOSTS": "shop.example, www.shop.example"}
        )

    def test_debug_is_off_unless_the_environment_says_true(self):
        """Attack: reading settings, SQL and source lines from Django's debug page.

        DEBUG is off when the variable is missing, and also for values that
        merely look like "yes".
        """
        self.assertIs(self.production["DEBUG"], False)
        for value in ("", "1", "yes", "on", "False", "true "):
            with self.subTest(DEBUG=value):
                loaded = load_settings({**PRODUCTION_ENV, "DEBUG": value})
                self.assertIs(loaded["DEBUG"], False)

    def test_site_refuses_to_start_without_a_secret_key(self):
        """Attack: forging session cookies with a signing key everybody knows.

        The key written in settings.py is for development only. With DEBUG
        off and no SECRET_KEY the site must stop rather than fall back on it.
        """
        for env in ({}, {"SECRET_KEY": ""}, {"DEBUG": "False"}):
            with self.subTest(env=env):
                with self.assertRaisesMessage(ImproperlyConfigured, "SECRET_KEY"):
                    load_settings({"DATABASE_URL": PRODUCTION_ENV["DATABASE_URL"], **env})

    def test_development_key_is_never_the_production_key(self):
        """The fallback key appears only together with DEBUG=True."""
        development = load_settings({"DEBUG": "True"})
        self.assertTrue(development["SECRET_KEY"])
        self.assertNotEqual(self.production["SECRET_KEY"], development["SECRET_KEY"])

    def test_https_is_enforced(self):
        """Attack: reading or changing traffic on the way (open Wi-Fi, a proxy).

        Plain http is redirected to https, and HSTS tells browsers to use
        https by themselves for a year, sub-domains included.
        """
        self.assertIs(self.production["SECURE_SSL_REDIRECT"], True)
        self.assertGreaterEqual(self.production["SECURE_HSTS_SECONDS"], ONE_YEAR)
        self.assertIs(self.production["SECURE_HSTS_INCLUDE_SUBDOMAINS"], True)
        # The host ends the HTTPS connection and tells Django so in this header;
        # without it Django would think every request is http and loop.
        self.assertEqual(
            self.production["SECURE_PROXY_SSL_HEADER"],
            ("HTTP_X_FORWARDED_PROTO", "https"),
        )

    def test_cookies_travel_over_https_only(self):
        """Attack: stealing the session cookie from a single plain-http request."""
        self.assertIs(self.production["SESSION_COOKIE_SECURE"], True)
        self.assertIs(self.production["CSRF_COOKIE_SECURE"], True)

    def test_cookie_flags_are_not_weakened(self):
        """Attack: a script reading the session cookie, or another site sending it.

        Django's defaults are right (HttpOnly on the session cookie,
        SameSite=Lax on both); the settings file must not switch them off.
        """
        self.assertIs(self.production.get("SESSION_COOKIE_HTTPONLY", True), True)
        for name in ("SESSION_COOKIE_SAMESITE", "CSRF_COOKIE_SAMESITE"):
            self.assertIn(self.production.get(name, "Lax"), ("Lax", "Strict"))

    def test_framing_and_type_sniffing_are_blocked(self):
        """Attack: clickjacking (our page inside an invisible frame on another
        site) and a browser guessing that an uploaded file is a script."""
        self.assertEqual(self.production["X_FRAME_OPTIONS"], "DENY")
        self.assertIs(self.production["SECURE_CONTENT_TYPE_NOSNIFF"], True)

    def test_allowed_hosts_is_an_exact_list(self):
        """Attack: a forged Host header, used to poison links the site builds.

        The list comes from the environment, holds exact names, and is
        empty (nothing allowed) rather than "*" when the variable is missing.
        """
        self.assertEqual(
            self.production["ALLOWED_HOSTS"], ["shop.example", "www.shop.example"]
        )
        self.assertEqual(load_settings(PRODUCTION_ENV)["ALLOWED_HOSTS"], [])
        for hosts in (self.production["ALLOWED_HOSTS"], settings.ALLOWED_HOSTS):
            self.assertNotIn("*", hosts)

    def test_password_rules_are_all_switched_on(self):
        """Attack: guessing weak passwords ("12345678", "password", the username)."""
        names = [
            rule["NAME"].rsplit(".", 1)[1]
            for rule in self.production["AUTH_PASSWORD_VALIDATORS"]
        ]
        self.assertEqual(
            sorted(names),
            [
                "CommonPasswordValidator",
                "MinimumLengthValidator",
                "NumericPasswordValidator",
                "UserAttributeSimilarityValidator",
            ],
        )

    def test_security_middleware_is_installed_in_the_right_order(self):
        """Attack surface: a protection that is configured but never runs.

        Each of these adds one defence to every request. SecurityMiddleware
        comes first so the HTTPS redirect happens before anything else, and
        the session must be loaded before the login is read from it.
        """
        middleware = self.production["MIDDLEWARE"]
        self.assertEqual(middleware[0], "django.middleware.security.SecurityMiddleware")
        for name in (
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
            "django.middleware.clickjacking.XFrameOptionsMiddleware",
        ):
            self.assertIn(name, middleware)
        self.assertLess(
            middleware.index("django.contrib.sessions.middleware.SessionMiddleware"),
            middleware.index("django.contrib.auth.middleware.AuthenticationMiddleware"),
        )

    def test_uploads_go_to_blob_storage_only_with_a_token(self):
        """The storage for uploads follows the token, and no token is in the file."""
        self.assertEqual(self.production["BLOB_READ_WRITE_TOKEN"], "")
        with_token = load_settings({**PRODUCTION_ENV, "BLOB_READ_WRITE_TOKEN": "t"})
        self.assertEqual(
            with_token["STORAGES"]["default"]["BACKEND"], "stagger.storage.BlobStorage"
        )


# The HTTPS values of production, switched on for the requests below.
@override_settings(
    SECURE_SSL_REDIRECT=True,
    SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    SECURE_HSTS_SECONDS=ONE_YEAR,
    SECURE_HSTS_INCLUDE_SUBDOMAINS=True,
    SESSION_COOKIE_SECURE=True,
    CSRF_COOKIE_SECURE=True,
)
class ResponseHeaderTests(TestCase):
    """What a browser actually receives when the production values are on."""

    def test_plain_http_is_redirected_to_https(self):
        """Attack: a visitor typing the address without https on a hostile network."""
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response["Location"].startswith("https://"))

    def test_request_forwarded_as_https_is_served(self):
        """The host's "this came in over https" header is believed: no redirect loop."""
        response = self.client.get(reverse("login"), headers={"x-forwarded-proto": "https"})
        self.assertEqual(response.status_code, 200)

    def test_every_page_carries_the_protective_headers(self):
        """Attack: clickjacking, type sniffing, protocol downgrade, leaking addresses.

        Read from a real response: no framing, no type guessing, https for
        a year, and no full address sent to other sites in the Referer.
        """
        response = self.client.get(reverse("home"), secure=True)
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(
            response["Strict-Transport-Security"],
            f"max-age={ONE_YEAR}; includeSubDomains",
        )
        self.assertEqual(response["Referrer-Policy"], "same-origin")
        self.assertEqual(response["Cross-Origin-Opener-Policy"], "same-origin")

    def test_session_and_csrf_cookies_carry_their_flags(self):
        """Attack: a script or a plain-http request getting hold of the cookies.

        After a login the session cookie is HttpOnly (no script can read
        it), Secure (https only) and SameSite=Lax (not sent with another
        site's POST). The CSRF cookie is Secure and SameSite=Lax.
        """
        User.objects.create_user(username="ann", password=PASSWORD)
        self.client.get(reverse("login"), secure=True)  # sets the CSRF cookie
        response = self.client.post(
            reverse("login"), {"username": "ann", "password": PASSWORD}, secure=True
        )
        session = response.cookies["sessionid"]
        self.assertTrue(session["httponly"])
        self.assertTrue(session["secure"])
        self.assertEqual(session["samesite"], "Lax")
        csrf = self.client.cookies["csrftoken"]
        self.assertTrue(csrf["secure"])
        self.assertEqual(csrf["samesite"], "Lax")

    @override_settings(ALLOWED_HOSTS=["shop.example"])
    def test_unknown_host_header_is_refused(self):
        """Attack: a request whose Host header names the attacker's domain."""
        evil = self.client.get("/", secure=True, headers={"host": "evil.example"})
        self.assertEqual(evil.status_code, 400)
        good = self.client.get("/", secure=True, headers={"host": "shop.example"})
        self.assertEqual(good.status_code, 200)

    def test_error_pages_do_not_show_debug_details(self):
        """Attack: reading paths, settings or the URL table from an error page.

        A missing page gives our own short 404, not Django's debug page.
        """
        response = self.client.get("/no-such-page/", secure=True)
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertNotContains(response, "URLconf", status_code=404)
        self.assertNotContains(response, "Traceback", status_code=404)

    def test_pages_send_a_content_security_policy(self):
        """Attack: a script that got into a page despite the escaping.

        The Content-Security-Policy header is the second line of defence
        against XSS; it tells the browser which script sources are allowed
        and refuses the rest (see stagger/middleware.py).
        """
        response = self.client.get(reverse("home"), secure=True)
        self.assertIn("Content-Security-Policy", response.headers)

    def test_policy_refuses_inline_scripts_and_framing(self):
        """Attack: an injected <script> block, or our page inside a frame.

        Scripts may come from our own files and the CDN only, and nowhere
        does the policy allow inline code.
        """
        policy = self.client.get(reverse("home"), secure=True)["Content-Security-Policy"]
        self.assertIn("script-src 'self' https://cdn.jsdelivr.net;", policy)
        self.assertNotIn("unsafe-inline", policy)
        self.assertNotIn("unsafe-eval", policy)
        self.assertIn("frame-ancestors 'none'", policy)

    def test_error_and_missing_pages_carry_the_policy_too(self):
        """The header is on every response, not only on pages that load."""
        response = self.client.get("/no-such-page/", secure=True)
        self.assertIn("Content-Security-Policy", response.headers)
