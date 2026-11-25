"""Security tests for picture uploads on the /manage/ product pages.

The attack behind all of them: a staff account (or somebody who stole one)
uploads a file that is not a harmless picture, and the shop then serves it
to every customer from its own address. The rule in backoffice/forms.py is
that Pillow must be able to read the bytes as a JPEG, PNG or WebP of at
most 4 MB; the file name and the content type the browser sent count for
nothing, because the sender writes both.
"""

import struct
import unittest
import zlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from backoffice.forms import MAX_UPLOAD_BYTES, ProductForm, check_image_upload
from catalog.models import Brand, Category, Product

SCRIPT = b"<script>alert(document.cookie)</script>"
SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)">'
    b"<script>alert(document.cookie)</script></svg>"
)


def picture(image_format="PNG"):
    """The bytes of a real, tiny picture in the given format."""
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "red").save(buffer, image_format)
    return buffer.getvalue()


def upload(name, content, content_type="image/png"):
    """Wrap bytes as the browser would send them, with any name and type."""
    return SimpleUploadedFile(name, content, content_type=content_type)


def png_claiming_size(width, height):
    """A few bytes of PNG whose header claims to be width x height pixels.

    A PNG is a signature followed by chunks; each chunk is its length, a
    four-letter kind, the data and a checksum. Only the header chunk (IHDR)
    is honest work here: it states the size. The pixel data is almost empty.
    """

    def chunk(kind, data):
        checksum = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\x00"))
        + chunk(b"IEND", b"")
    )


class ImageCheckTests(TestCase):
    """check_image_upload() itself: the one function every upload goes through."""

    def assert_refused(self, file):
        """The check must raise the form's validation error for this file."""
        with self.assertRaises(ValidationError):
            check_image_upload(file)

    def test_real_pictures_in_the_three_formats_pass(self):
        """The honest case, so the refusals below are not just "refuse everything"."""
        for image_format, name in [("PNG", "a.png"), ("JPEG", "a.jpg"), ("WEBP", "a.webp")]:
            with self.subTest(format=image_format):
                file = upload(name, picture(image_format))
                self.assertIs(check_image_upload(file), file)
                # The read position is back at the start, ready to be saved.
                self.assertEqual(file.tell(), 0)

    def test_oversized_file_is_refused(self):
        """Attack: filling the storage, or the host's request limit, with one file.

        A real PNG padded to one byte over the limit is refused; the same
        picture padded to exactly the limit passes.
        """
        real = picture()
        at_limit = real + b"\0" * (MAX_UPLOAD_BYTES - len(real))
        self.assertEqual(len(at_limit), MAX_UPLOAD_BYTES)
        check_image_upload(upload("ok.png", at_limit))
        self.assert_refused(upload("big.png", at_limit + b"\0"))

    def test_other_files_renamed_to_png_are_refused(self):
        """Attack: a web page, a program or an archive given a picture's name.

        Each is sent as "photo.png" with the type image/png. Pillow reads
        the bytes, finds no picture and the upload is refused.
        """
        fakes = {
            "html page": b"<!doctype html><html><body>" + SCRIPT + b"</body></html>",
            "javascript": b"alert(document.cookie);",
            "php": b"<?php system($_GET['c']); ?>",
            "windows program": b"MZ\x90\x00" + b"\0" * 200,
            "pdf": b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n",
            "zip": b"PK\x03\x04" + b"\0" * 200,
            "empty file": b"",
            "png signature only": b"\x89PNG\r\n\x1a\n",
            "half a png": picture()[:40],
        }
        for kind, content in fakes.items():
            with self.subTest(kind=kind):
                self.assert_refused(upload("photo.png", content))

    def test_svg_is_refused_under_any_name(self):
        """Attack: an SVG, which is a "picture" that can carry JavaScript.

        Opened directly from our address it would run its script as if it
        were a page of the shop. SVG is text, not pixels, so Pillow cannot
        read it, whatever name and type it arrives with.
        """
        for name, content_type in [
            ("logo.svg", "image/svg+xml"),
            ("logo.png", "image/png"),
            ("logo.jpg", "image/jpeg"),
            ("logo.svg.png", "image/png"),
        ]:
            with self.subTest(name=name):
                self.assert_refused(upload(name, SVG, content_type))

    def test_real_pictures_in_other_formats_are_refused(self):
        """Attack surface: formats we never meant to serve (GIF, BMP, TIFF, ICO).

        They are real pictures and Pillow reads them, but only JPEG, PNG
        and WebP are on the list. Named .png to show the name is ignored.
        """
        for image_format in ("GIF", "BMP", "TIFF", "ICO"):
            with self.subTest(format=image_format):
                self.assert_refused(upload("photo.png", picture(image_format)))

    def test_pixel_bomb_is_refused(self):
        """Attack: a tiny file whose header claims 50,000 x 50,000 pixels.

        Decoding it would need gigabytes of memory. Pillow refuses such a
        header outright, so the 100-byte file never gets that far.
        """
        bomb = png_claiming_size(50_000, 50_000)
        self.assertLess(len(bomb), 200)
        self.assert_refused(upload("bomb.png", bomb))

    @unittest.expectedFailure  # check_image_upload accepts bytes appended after the picture (backend)
    def test_picture_with_script_appended_is_refused(self):
        """Attack: a real PNG with a script glued to its end (a "polyglot").

        Expected to fail today. Pillow stops reading at the end of the
        picture, so the extra bytes go unnoticed and are stored and served
        with it. Browsers show the file as a picture (we also send
        nosniff), so the script does not run; the weakness is that the
        shop stores and hands out bytes it never looked at.
        """
        self.assert_refused(upload("photo.png", picture() + SCRIPT))


@override_settings(SECURE_SSL_REDIRECT=False)
class ProductUploadTests(TestCase):
    """The same rules seen from the product form and the page that uses it."""

    def setUp(self):
        """A brand and a category for the product, and a privileged user."""
        self.brand = Brand.objects.create(name="Keyforge", slug="keyforge")
        self.category = Category.objects.create(name="Keyboards", slug="keyboards")
        self.client.force_login(
            User.objects.create_user(username="staff", role=User.Role.PRIVILEGED)
        )

    def product_data(self, **changes):
        """A valid product form without gallery rows."""
        data = {
            "name": "Nova 75",
            "slug": "nova-75",
            "price": "149.00",
            "stock": "3",
            "brand": self.brand.pk,
            "category": self.category.pk,
            "is_active": "on",
            "images-TOTAL_FORMS": "0",
            "images-INITIAL_FORMS": "0",
        }
        data.update(changes)
        return data

    def test_real_picture_with_a_dangerous_extension_is_refused(self):
        """Attack: a genuine PNG named shell.php, page.html or logo.svg.

        The bytes are fine, but the name decides how a server or browser
        treats the stored file later. The form accepts picture extensions only.
        """
        for name in ("shell.php", "page.html", "logo.svg", "run.exe", "noextension"):
            with self.subTest(name=name):
                form = ProductForm(
                    self.product_data(), {"iso_image": upload(name, picture())}
                )
                self.assertFalse(form.is_valid())
                self.assertIn("iso_image", form.errors)

    def test_bad_main_picture_saves_no_product(self):
        """Attack: hoping the product is saved even though its picture was refused.

        An SVG as the main picture gives the form back; no product exists.
        """
        response = self.client.post(
            reverse("manage_product_create"),
            self.product_data(iso_image=upload("logo.png", SVG)),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.exists())

    def test_bad_gallery_picture_saves_nothing_at_all(self):
        """Attack: a valid product form with one hostile gallery row.

        The product and its pictures are saved together or not at all, so
        the bad row stops the whole save.
        """
        response = self.client.post(
            reverse("manage_product_create"),
            self.product_data(
                **{
                    "images-TOTAL_FORMS": "2",
                    "images-0-image": upload("good.png", picture()),
                    "images-0-alt_text": "Front",
                    "images-0-order": "0",
                    "images-1-image": upload("bad.png", b"<html>" + SCRIPT),
                    "images-1-alt_text": "Back",
                    "images-1-order": "1",
                }
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.exists())

    def test_path_in_the_file_name_cannot_leave_the_upload_folder(self):
        """Attack: a file named ../../../templates/base.html to overwrite site files.

        Django keeps only the last part of the name, so the picture lands
        inside the upload folder under products/iso/.
        """
        with TemporaryDirectory() as media_root, self.settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                reverse("manage_product_create"),
                self.product_data(
                    iso_image=upload("../../../templates/evil.png", picture())
                ),
            )
            self.assertRedirects(response, reverse("manage_product_list"))
            stored = Product.objects.get().iso_image.name
            self.assertTrue(stored.startswith("products/iso/"))
            self.assertNotIn("..", stored)
            # The only file written anywhere under the folder is that picture.
            files = [path for path in Path(media_root).rglob("*") if path.is_file()]
            self.assertEqual(files, [Path(media_root) / stored])

    def test_customer_cannot_upload_at_all(self):
        """Attack: a plain customer posting a file to the product page.

        The role check runs before the form: 403, nothing saved.
        """
        self.client.force_login(User.objects.create_user(username="customer"))
        response = self.client.post(
            reverse("manage_product_create"),
            self.product_data(iso_image=upload("photo.png", picture())),
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Product.objects.exists())
