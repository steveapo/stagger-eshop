"""Forms of the /manage/ pages.

Every form names its fields one by one. A form built with "__all__" would
silently start accepting any column added to the model later.
"""

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.utils.text import slugify
from PIL import Image

from accounts.models import User
from catalog.models import Brand, Category, Product, ProductImage

# The live host refuses request bodies over about 4.5 MB, so one picture
# may take at most 4 MB and leave room for the rest of the form.
MAX_UPLOAD_BYTES = 4 * 1024 * 1024
# The names Pillow gives to the formats we accept.
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
# The bytes a file of each format ends with: the IEND chunk of a PNG (its
# name and its fixed checksum) and the "end of image" marker of a JPEG.
IMAGE_ENDINGS = {"PNG": b"IEND\xaeB`\x82", "JPEG": b"\xff\xd9"}


def has_bytes_after_picture(data, image_format):
    """True when something other than zero bytes follows the picture.

    Pillow stops reading where the picture ends, so a file made of a real
    picture with a script glued to its end (a "polyglot") passes as a
    picture. Stored whole, the shop would then keep and hand out bytes it
    never looked at. Zero bytes are let through: they carry nothing, and
    some tools pad files with them.
    """
    if image_format == "WEBP":
        # A WebP states its own length: bytes 4 to 7 hold the number of
        # bytes that follow them, lowest byte first.
        end = 8 + int.from_bytes(data[4:8], "little")
        return data[end:].strip(b"\0") != b""
    return not data.rstrip(b"\0").endswith(IMAGE_ENDINGS[image_format])


def check_image_upload(upload):
    """Refuse a picture that is too large or not a real JPEG, PNG or WebP.

    The file name and the content type header are both written by the
    sender, so "photo.png" sent as image/png may hold anything. Instead of
    trusting them we let Pillow read the bytes and tell us what they are.
    SVG never passes: it is text (and may carry scripts), not pixels, so
    Pillow cannot open it.
    """
    # On an edit page with no new file chosen the value is the stored file
    # (or False when "clear" was ticked); only a fresh upload is checked.
    if not isinstance(upload, UploadedFile):
        return upload
    if upload.size > MAX_UPLOAD_BYTES:
        raise ValidationError("The file is larger than 4 MB.")
    try:
        upload.seek(0)
        image = Image.open(upload)
        # verify() reads the whole file and raises if it is broken.
        image.verify()
        # The raw bytes, to look at how the file ends (at most 4 MB).
        upload.seek(0)
        data = upload.read()
    except Exception:
        # Pillow raises many different errors for bad files; all mean "no".
        raise ValidationError("Upload a JPEG, PNG or WebP image.")
    finally:
        # Put the read position back so the file can be saved from the start.
        upload.seek(0)
    if image.format not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError("Upload a JPEG, PNG or WebP image.")
    # This catches bytes glued to the end only. Text hidden inside the
    # picture (a comment field, for example) still passes; saving a fresh
    # copy made by Pillow would remove that too.
    if has_bytes_after_picture(data, image.format):
        raise ValidationError("The file holds extra data after the image.")
    return upload


class SlugFromNameMixin:
    """Fill an empty slug from the name, e.g. "Alto 65" becomes "alto-65"."""

    def __init__(self, *args, **kwargs):
        """Let the slug be left empty; clean_slug() below fills it."""
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False
        self.fields["slug"].help_text = "Leave empty to build it from the name."

    def clean_slug(self):
        """Use the typed slug, or build one from the name."""
        # Fields are cleaned in order and name comes before slug, so the
        # cleaned name is already there (unless the name itself was invalid).
        slug = self.cleaned_data["slug"] or slugify(self.cleaned_data.get("name", ""))
        if not slug:
            raise ValidationError("Type a slug: none can be built from this name.")
        return slug


class ProductForm(SlugFromNameMixin, forms.ModelForm):
    """Add or edit a product."""

    class Meta:
        model = Product
        fields = [
            "name",
            "slug",
            "description",
            "price",
            "stock",
            "brand",
            "category",
            "colour",
            "layout",
            "switch_type",
            "is_active",
            "iso_image",
        ]

    def clean_iso_image(self):
        """Check the main picture."""
        return check_image_upload(self.cleaned_data["iso_image"])


class ProductImageForm(forms.ModelForm):
    """One gallery picture of a product."""

    class Meta:
        model = ProductImage
        fields = ["image", "alt_text", "order"]

    def __init__(self, *args, **kwargs):
        """A gallery row without a picture makes no sense, so require one."""
        super().__init__(*args, **kwargs)
        self.fields["image"].required = True

    def clean_image(self):
        """Check the gallery picture."""
        return check_image_upload(self.cleaned_data["image"])


# The gallery rows shown under the product form. An inline formset is a list
# of ProductImageForm, all tied to one product. extra=2 shows two empty rows;
# can_delete adds a "delete" tick box to each existing row.
ProductImageFormSet = forms.inlineformset_factory(
    Product, ProductImage, form=ProductImageForm, extra=2, can_delete=True
)


class CategoryForm(SlugFromNameMixin, forms.ModelForm):
    """Add or edit a category."""

    class Meta:
        model = Category
        fields = ["name", "slug", "parent"]

    def __init__(self, *args, **kwargs):
        """Do not offer a category as its own parent."""
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["parent"].queryset = Category.objects.exclude(
                pk=self.instance.pk
            )


class BrandForm(SlugFromNameMixin, forms.ModelForm):
    """Add or edit a brand."""

    class Meta:
        model = Brand
        fields = ["name", "slug"]


def is_last_administrator(account):
    """True when no other administrator who can log in would remain."""
    return (
        not User.objects.filter(role=User.Role.ADMIN, is_active=True)
        .exclude(pk=account.pk)
        .exists()
    )


class UserRoleForm(forms.ModelForm):
    """Change the role of an account, and nothing else.

    Only "role" is listed, so a request that also posts a password or
    is_superuser changes neither: the form ignores fields it does not have.
    """

    class Meta:
        model = User
        fields = ["role"]

    def __init__(self, *args, acting_user, **kwargs):
        """Remember who is making the change (the logged-in administrator)."""
        super().__init__(*args, **kwargs)
        self.acting_user = acting_user

    def clean_role(self):
        """Stop the changes that could leave the shop without an administrator."""
        role = self.cleaned_data["role"]
        # While cleaning, self.instance still holds the role stored in the
        # database; the new value is copied onto it only afterwards.
        if role == self.instance.role:
            return role
        if self.instance.pk == self.acting_user.pk:
            raise ValidationError("You cannot change your own role.")
        if self.instance.is_administrator and is_last_administrator(self.instance):
            raise ValidationError("The last administrator cannot be demoted.")
        return role
