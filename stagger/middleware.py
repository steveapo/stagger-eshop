"""Sends the Content-Security-Policy header with every page.

The templates escape everything they print, which is the first defence
against XSS (a visitor's text running as a script). The policy is the
second: it tells the browser where scripts, styles and images may come
from, and the browser refuses everything else. A script that did slip into
a page would be inline, and inline scripts are not on the list.
"""

import base64
import hashlib

from django.conf import settings

# Bootstrap and Chart.js are loaded from this host (see templates/base.html
# and templates/analytics/dashboard.html).
CDN = "https://cdn.jsdelivr.net"
# Uploaded pictures live in a Vercel Blob store; each store has its own
# subdomain of this host.
BLOB_HOST = "https://*.public.blob.vercel-storage.com"


def inline_style_hash(template_name):
    """Return the CSP token that allows the <style> block of one template.

    The browser accepts an inline <style> when the policy lists the
    SHA-256 hash of its exact text. Reading the text from the file means a
    later edit of the template changes the hash with it.
    """
    html = (settings.BASE_DIR / "templates" / template_name).read_text()
    css = html.split("<style>")[1].split("</style>")[0]
    digest = hashlib.sha256(css.encode()).digest()
    return f"'sha256-{base64.b64encode(digest).decode()}'"


def build_policy():
    """Put the policy together, one directive per line."""
    # Widened by the smallest amount: 500.html has to work when the rest of
    # the site is broken, so its styles are written in the page instead of a
    # static file. Its hash allows that one block and no other inline style.
    error_page_style = inline_style_hash("500.html")
    return "; ".join(
        [
            # Anything not named below (fonts, fetch() calls): our own site only.
            "default-src 'self'",
            # No 'unsafe-inline': a <script> written inside a page never runs.
            f"script-src 'self' {CDN}",
            f"style-src 'self' {CDN} {error_page_style}",
            # data: is for the small pictures Bootstrap's CSS carries inside
            # itself (the arrow of a select box, the tick of a checkbox).
            f"img-src 'self' data: {BLOB_HOST}",
            "object-src 'none'",  # no plugins (Flash, Java applets)
            "base-uri 'self'",  # a <base> tag cannot repoint relative links
            "form-action 'self'",  # forms post to this site only
            "frame-ancestors 'none'",  # nobody may show our pages in a frame
        ]
    )


class ContentSecurityPolicyMiddleware:
    """Adds the same policy header to every response that passes through."""

    def __init__(self, get_response):
        """Django calls this once at start-up; the policy is built once too."""
        self.get_response = get_response
        self.policy = build_policy()

    def __call__(self, request):
        """Let the rest of the site answer, then add the header."""
        response = self.get_response(request)
        # Development only: with DEBUG on, a 404 or 500 is Django's own
        # debug page, which is built from inline styles and scripts and
        # would be unreadable under the policy. The live site (DEBUG off)
        # shows our 404.html and 500.html instead and always gets the header.
        if settings.DEBUG and response.status_code in (404, 500):
            return response
        response["Content-Security-Policy"] = self.policy
        return response
