"""Tests for how static files (CSS, JS, images) are named and found."""

import re

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase

from .test_settings import PRODUCTION_ENV, load_settings

# {% static 'css/site.css' %} or {% static "css/site.css" %}
STATIC_TAG = re.compile(r"""\{%\s*static\s+['"]([^'"]+)['"]""")


class StaticStorageTests(SimpleTestCase):
    def test_live_site_uses_hashed_names(self):
        # Vercel's build looks for this exact name to keep staticfiles.json
        # next to the app, so a subclass or another spelling would break it.
        live = load_settings(PRODUCTION_ENV)
        self.assertEqual(
            live["STORAGES"]["staticfiles"]["BACKEND"],
            "whitenoise.storage.CompressedManifestStaticFilesStorage",
        )

    def test_development_needs_no_collectstatic(self):
        development = load_settings({"DEBUG": "True"})
        self.assertEqual(
            development["STORAGES"]["staticfiles"]["BACKEND"],
            "whitenoise.storage.CompressedStaticFilesStorage",
        )

    def test_every_static_tag_names_a_file_that_exists(self):
        # On the live site a name that is not in staticfiles.json makes the
        # page fail with an error. This catches a typo before it ships.
        missing = []
        for template in (settings.BASE_DIR / "templates").rglob("*.html"):
            for name in STATIC_TAG.findall(template.read_text()):
                if finders.find(name) is None:
                    missing.append(f"{template.name}: {name}")
        self.assertEqual(missing, [])
