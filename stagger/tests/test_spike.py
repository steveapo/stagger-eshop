"""Tests for the temporary upload check page (stagger/spike.py)."""

import io
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, override_settings
from PIL import Image

UPLOAD_URL = "/spike/upload/"


def png_file(name="key.png"):
    """Build a real 1x1 PNG in memory, as a browser would upload it."""
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1)).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class UploadCheckTests(SimpleTestCase):
    # secure=True makes the test client use https, so the result is the same
    # whether or not the HTTPS redirect is switched on.

    @override_settings(SPIKE_UPLOAD_ENABLED=False)
    def test_page_is_missing_when_switched_off(self):
        self.assertEqual(self.client.get(UPLOAD_URL, secure=True).status_code, 404)
        response = self.client.post(UPLOAD_URL, {"image": png_file()}, secure=True)
        self.assertEqual(response.status_code, 404)

    @override_settings(SPIKE_UPLOAD_ENABLED=True)
    def test_upload_is_saved_and_its_url_shown(self):
        # The storage is replaced by a fake, so nothing leaves this machine.
        with mock.patch("stagger.spike.default_storage") as storage:
            storage.save.return_value = "stored-name"
            storage.url.return_value = "https://blob.example/key-abc.png"
            response = self.client.post(UPLOAD_URL, {"image": png_file()}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(storage.save.call_args.args[0], "spike/key.png")
        storage.url.assert_called_once_with("stored-name")
        self.assertContains(response, "https://blob.example/key-abc.png")

    @override_settings(SPIKE_UPLOAD_ENABLED=True)
    def test_post_without_csrf_token_is_refused(self):
        # The normal test client skips the CSRF check; this one applies it.
        strict_client = Client(enforce_csrf_checks=True)
        self.assertContains(strict_client.get(UPLOAD_URL, secure=True), "csrfmiddlewaretoken")
        response = strict_client.post(UPLOAD_URL, {"image": png_file()}, secure=True)
        self.assertEqual(response.status_code, 403)

    @override_settings(SPIKE_UPLOAD_ENABLED=True)
    def test_file_over_the_size_limit_is_rejected(self):
        # Shrink the limit instead of building a 4 MB file.
        with mock.patch("stagger.spike.MAX_UPLOAD_BYTES", 10), mock.patch(
            "stagger.spike.default_storage"
        ) as storage:
            response = self.client.post(UPLOAD_URL, {"image": png_file()}, secure=True)

        storage.save.assert_not_called()
        self.assertContains(response, "too large")
