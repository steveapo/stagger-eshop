"""Security tests for BlobStorage, the class that sends uploads to the host.

Nothing here touches the network: urlopen, the one function that would,
is replaced by a stand-in for the length of each test.
"""

import json
from io import BytesIO
from unittest import mock

from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings

from stagger.storage import MAX_FILE_SIZE, BlobStorage


def fake_urlopen(request, timeout=None):
    """Stand-in for urlopen: remember the request, answer like the Blob API."""
    fake_urlopen.requests.append(request)
    response = mock.MagicMock()
    response.__enter__.return_value = BytesIO(
        json.dumps({"url": "https://blob.example/products/a.png"}).encode()
    )
    return response


@override_settings(BLOB_READ_WRITE_TOKEN="test-token")
class BlobStorageTests(SimpleTestCase):
    """What leaves the server when a file is saved."""

    def setUp(self):
        """Replace urlopen and start with an empty list of seen requests."""
        fake_urlopen.requests = []
        patcher = mock.patch("stagger.storage.urlopen", fake_urlopen)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_token_travels_in_a_header_never_in_the_address(self):
        """Attack: reading the storage token from logs that record addresses.

        The token is sent in the Authorization header, over https, and to
        the host's own API only.
        """
        BlobStorage().save("products/a.png", ContentFile(b"picture bytes"))
        request = fake_urlopen.requests[0]
        self.assertTrue(request.full_url.startswith("https://vercel.com/api/blob/"))
        self.assertNotIn("test-token", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")

    def test_odd_file_name_stays_inside_the_query_string(self):
        """Attack: a file name with & or # in it, to add parameters to the API call.

        The name is URL-encoded, so it stays one value.
        """
        BlobStorage()._save("a&access=private#x.png", ContentFile(b"x"))
        address = fake_urlopen.requests[0].full_url
        self.assertIn("pathname=a%26access%3Dprivate%23x.png", address)

    def test_oversized_content_is_refused_by_the_storage_itself(self):
        """Attack: a large file saved through a path that skips the form checks.

        The forms have a 4 MB limit, but code that saves a file directly
        (Django's admin, a later feature) never runs them. The storage
        checks the size itself and sends nothing.
        """
        with self.assertRaises(Exception):
            BlobStorage()._save("big.png", ContentFile(b"\0" * (5 * 1024 * 1024)))
        self.assertEqual(fake_urlopen.requests, [])

    def test_content_of_exactly_the_limit_is_still_uploaded(self):
        """The limit refuses files above 4 MB, not the 4 MB file itself."""
        BlobStorage()._save("edge.png", ContentFile(b"\0" * MAX_FILE_SIZE))
        self.assertEqual(len(fake_urlopen.requests), 1)
