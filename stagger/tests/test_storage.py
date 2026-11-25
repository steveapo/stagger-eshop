"""Tests for the Vercel Blob storage backend. No real network call is made."""

import json
from unittest import mock

from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings

from stagger.storage import BlobStorage

BLOB_URL = "https://store123.public.blob.vercel-storage.com/products/board-a1b2c3.png"


class BlobStorageTests(SimpleTestCase):
    @override_settings(BLOB_READ_WRITE_TOKEN="test-token")
    def test_save_uploads_and_url_points_to_blob(self):
        # Stand-in for the HTTP response: a context manager whose read()
        # returns the JSON that the Blob API sends back after an upload.
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(
            {"url": BLOB_URL}
        ).encode()

        with mock.patch("stagger.storage.urlopen", return_value=response) as urlopen:
            name = BlobStorage().save("products/board.png", ContentFile(b"image-bytes"))

        # Exactly one request went out: a PUT carrying the file and the token.
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_method(), "PUT")
        self.assertEqual(request.data, b"image-bytes")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")
        self.assertIn("pathname=products%2Fboard.png", request.full_url)

        # The saved name leads back to the URL the API returned.
        self.assertEqual(BlobStorage().url(name), BLOB_URL)

    @override_settings(BLOB_READ_WRITE_TOKEN="test-token")
    def test_delete_asks_the_api_to_remove_the_blob(self):
        with mock.patch("stagger.storage.urlopen") as urlopen:
            BlobStorage().delete(BLOB_URL)

        # One POST to the delete endpoint, naming the blob URL as JSON.
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertTrue(request.full_url.endswith("/delete"))
        self.assertEqual(json.loads(request.data), {"urls": [BLOB_URL]})
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")

    def test_exists_is_always_false(self):
        # The API adds a random suffix to every name, so nothing ever clashes.
        self.assertFalse(BlobStorage().exists("products/board.png"))
