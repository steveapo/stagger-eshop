"""Store uploaded files in Vercel Blob instead of on the server's disk.

The host's disk is read-only and wiped between requests, so an uploaded
product image cannot be written to a media/ folder there. Django lets us
replace "where files go" with a Storage class; this one sends each file to
the Vercel Blob HTTP API and remembers the public URL it gets back.

settings.STORAGES selects it only when BLOB_READ_WRITE_TOKEN is set.
"""

import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.files.storage import Storage

# Upload endpoint and version, as used by Vercel's own Blob SDK.
BLOB_API_URL = "https://vercel.com/api/blob/"
BLOB_API_VERSION = "12"


class BlobStorage(Storage):
    """Upload-only storage: save a file, then hand out its public URL."""

    def _save(self, name, content):
        """Upload `content` and return the blob URL as the stored name.

        Whatever _save returns is what Django writes in the database column
        of an ImageField, so storing the full URL means url() needs no lookup.
        """
        request = Request(
            # The file's path travels in the query string, e.g. ?pathname=products%2Fa.png
            BLOB_API_URL + "?" + urlencode({"pathname": name}),
            data=content.read(),
            method="PUT",
            headers={
                "Authorization": f"Bearer {settings.BLOB_READ_WRITE_TOKEN}",
                "x-api-version": BLOB_API_VERSION,
                # Shop images are public, like any image on a web page.
                "x-vercel-blob-access": "public",
                # The API appends random characters to the name, so two
                # uploads called "photo.png" never overwrite each other.
                "x-add-random-suffix": "1",
            },
        )
        # urlopen raises an error on a failed upload (4xx/5xx), so a broken
        # upload stops the save instead of storing a dead link.
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read())["url"]

    def url(self, name):
        """`name` already is the blob URL returned by _save."""
        return name

    def exists(self, name):
        """Always False: the random suffix makes every stored name unique."""
        return False
