"""Security tests for the avatar upload on the profile page.

Unlike product pictures, an avatar can be uploaded by any customer, so
this is the upload an outsider reaches first.
"""

from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from accounts.forms import MAX_AVATAR_BYTES, ProfileForm
from accounts.models import User

SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


def png_bytes():
    """The bytes of a real, tiny PNG."""
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "blue").save(buffer, "PNG")
    return buffer.getvalue()


class AvatarUploadTests(TestCase):
    """ProfileForm with a file: what gets through and what does not."""

    def form_with(self, name, content, content_type="image/png"):
        """Build the profile form of a customer with one uploaded avatar."""
        user = User.objects.create_user(username=f"user{User.objects.count()}")
        avatar = SimpleUploadedFile(name, content, content_type=content_type)
        return ProfileForm({"email": "a@example.com"}, {"avatar": avatar}, instance=user)

    def test_real_png_is_accepted(self):
        """The honest case, so the refusals below mean something."""
        self.assertTrue(self.form_with("me.png", png_bytes()).is_valid())

    def test_svg_avatar_is_refused(self):
        """Attack: a customer uploads an SVG holding a script as their avatar."""
        for name in ("me.svg", "me.png"):
            with self.subTest(name=name):
                form = self.form_with(name, SVG)
                self.assertFalse(form.is_valid())
                self.assertIn("avatar", form.errors)

    def test_gif_avatar_is_refused(self):
        """Attack surface: a real picture in a format we never meant to serve.

        Pillow reads GIF, so ImageField alone would accept it. Only JPEG,
        PNG and WebP are allowed, the same list as for product pictures.
        """
        buffer = BytesIO()
        Image.new("RGB", (10, 10), "blue").save(buffer, "GIF")
        for name in ("me.gif", "me.png"):
            with self.subTest(name=name):
                form = self.form_with(name, buffer.getvalue(), "image/gif")
                self.assertFalse(form.is_valid())
                self.assertIn("avatar", form.errors)

    def test_non_image_and_wrong_extension_are_refused(self):
        """Attack: a web page named like a picture, and a picture named like a page."""
        for name, content in [
            ("me.png", b"<html><script>alert(1)</script></html>"),
            ("me.html", png_bytes()),
            ("me.php", png_bytes()),
        ]:
            with self.subTest(name=name):
                self.assertFalse(self.form_with(name, content).is_valid())

    def test_oversized_avatar_is_refused(self):
        """Attack: any customer filling the storage with very large files."""
        too_big = png_bytes() + b"\0" * MAX_AVATAR_BYTES
        form = self.form_with("me.png", too_big)
        self.assertFalse(form.is_valid())
        self.assertIn("avatar", form.errors)
