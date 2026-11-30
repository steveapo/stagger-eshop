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
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import Storage

# Upload endpoint and version, as used by Vercel's own Blob SDK.
BLOB_API_URL = "https://vercel.com/api/blob/"
BLOB_API_VERSION = "12"

# Largest file the storage accepts: 4 MB. The host refuses a request above
# 4.5 MB, so anything bigger could not have been uploaded properly anyway.
MAX_FILE_SIZE = 4 * 1024 * 1024


class BlobStorage(Storage):
    """Save a file, hand out its public URL, delete it again.

    Reading a file back in Python (open()) is not supported: pages show
    images through their URL, so nothing in the shop needs it.
    """

    def _headers(self):
        """Headers every API call needs: who we are and which API version."""
        return {
            "Authorization": f"Bearer {settings.BLOB_READ_WRITE_TOKEN}",
            "x-api-version": BLOB_API_VERSION,
        }

    def _save(self, name, content):
        """Upload `content` and return the blob URL as the stored name.

        Whatever _save returns is what Django writes in the database column
        of an ImageField, so storing the full URL means url() needs no lookup.
        """
        # The upload forms check the size too, but every save ends up here,
        # so this is the one place no code path can skip. Django answers a
        # SuspiciousFileOperation with "400 Bad Request".
        if content.size > MAX_FILE_SIZE:
            raise SuspiciousFileOperation(
                f"{name} is larger than {MAX_FILE_SIZE // (1024 * 1024)} MB."
            )
        request = Request(
            # The file's path travels in the query string, e.g. ?pathname=products%2Fa.png
            BLOB_API_URL + "?" + urlencode({"pathname": name}),
            data=content.read(),
            method="PUT",
            headers={
                **self._headers(),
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

    def delete(self, name):
        """Remove the blob stored under `name` (its URL) from the store.

        Called by Django when code runs e.g. product_image.image.delete().
        """
        request = Request(
            BLOB_API_URL + "delete",
            data=json.dumps({"urls": [name]}).encode(),
            method="POST",
            headers={**self._headers(), "Content-Type": "application/json"},
        )
        urlopen(request, timeout=30).close()

    def exists(self, name):
        """Always False: the random suffix makes every stored name unique."""
        return False
