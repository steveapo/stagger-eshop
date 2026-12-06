"""Tests for the custom error pages (403, 404, 500).

Django only shows these templates when DEBUG is off, so every test switches
it off. The two views below exist only for these tests: one raises an
unexpected error (500) and one refuses access (403). They are wired in
through the small URL table at the bottom of this module.
"""

from django.core.exceptions import PermissionDenied
from django.test import SimpleTestCase, override_settings
from django.urls import include, path


def broken_view(request):
    raise RuntimeError("deliberate error for the 500 page test")


def forbidden_view(request):
    raise PermissionDenied


# Test-only URL table: the real site plus the two views above.
urlpatterns = [
    path("test-broken/", broken_view),
    path("test-forbidden/", forbidden_view),
    path("", include("stagger.urls")),
]


# SimpleTestCase refuses every database query, so these tests also prove
# that none of the error pages needs the database.
@override_settings(DEBUG=False)
class ErrorPageTests(SimpleTestCase):
    def test_404_page_is_custom(self):
        # secure=True: with DEBUG off the site may redirect http to https.
        response = self.client.get("/no-such-page/", secure=True)
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "Page not found", status_code=404)

    def test_favicon_is_not_a_404(self):
        # Browsers request /favicon.ico by themselves; it must be the real
        # file, not the "Page not found" page.
        response = self.client.get("/favicon.ico", secure=True)
        self.assertEqual(response.status_code, 200)

    def test_robots_txt_keeps_private_pages_out(self):
        # Served from static/root by WhiteNoise, like the favicon.
        response = self.client.get("/robots.txt", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/plain"))
        text = b"".join(response.streaming_content).decode()
        for path in ("/manage/", "/dashboard/", "/accounts/", "/cart/", "/checkout/", "/orders/"):
            self.assertIn(f"Disallow: {path}", text)
        self.assertIn("Allow: /\n", text)

    @override_settings(ROOT_URLCONF="stagger.tests.test_errors")
    def test_500_page_is_custom(self):
        # By default the test client re-raises the view's error in the test.
        # Switched off, it returns the 500 page a real visitor would get.
        self.client.raise_request_exception = False
        # assertLogs keeps the expected error report out of the test output.
        with self.assertLogs("django.request", level="ERROR"):
            response = self.client.get("/test-broken/", secure=True)
        self.assertEqual(response.status_code, 500)
        self.assertTemplateUsed(response, "500.html")
        self.assertContains(response, "Something went wrong", status_code=500)

    @override_settings(ROOT_URLCONF="stagger.tests.test_errors")
    def test_forbidden_page_is_custom(self):
        with self.assertLogs("django.request", level="WARNING"):
            response = self.client.get("/test-forbidden/", secure=True)
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, "403.html")
        self.assertContains(response, "Access denied", status_code=403)
