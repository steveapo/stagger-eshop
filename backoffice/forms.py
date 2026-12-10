"""Forms of the /manage/ pages.

Every form names its fields one by one. A form built with "__all__" would
silently start accepting any column added to the model later.
"""

from django import forms
from django.contrib.auth.forms import UserCreationForm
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

    # How product_form.html lays the fields out. Each tuple is one row; short
    # fields share a row on a wide screen. The main column holds what the
    # product is, the side column what the shop sells it for and shows.
    MAIN_ROWS = [
        ("name", "slug"),
        ("brand", "category"),
        ("layout", "switch_type", "colour"),
        ("description",),
    ]
    SIDE_ROWS = [
        ("price", "stock"),
        ("is_active",),
        ("iso_image",),
    ]

    def _rows(self, rows):
        """The rows above as lists of bound fields, for the template."""
        return [[self[name] for name in row] for row in rows]

    def main_rows(self):
        """Rows of the main column."""
        return self._rows(self.MAIN_ROWS)

    def side_rows(self):
        """Rows of the side column."""
        return self._rows(self.SIDE_ROWS)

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


def email_taken(email, exclude_pk=None):
    """True when another account already uses this email (letter case ignored).

    accounts.forms has the same check, but it imports this module, so this
    module cannot import it back without an import circle.
    """
    matches = User.objects.filter(email__iexact=email)
    if exclude_pk is not None:
        matches = matches.exclude(pk=exclude_pk)
    return matches.exists()


class UserCreateForm(UserCreationForm):
    """An administrator opens an account for someone, with any role.

    UserCreationForm already checks that the username is free, that the two
    passwords match and that the password passes AUTH_PASSWORD_VALIDATORS.
    """

    email = forms.EmailField(required=True)

    class Meta:
        model = User
        # password1 and password2 are declared by UserCreationForm itself.
        fields = ["username", "email", "first_name", "last_name", "role"]

    def clean_email(self):
        """Refuse an email that another account already uses."""
        email = self.cleaned_data["email"]
        if email_taken(email):
            raise ValidationError("An account with this email already exists.")
        return email


class UserEditForm(forms.ModelForm):
    """Change an account's email, name, role and whether it may log in.

    The password is not here on purpose: changing it is the account
    owner's job (the password reset page). Fields not listed, such as
    password or is_superuser, are ignored even when a request posts them.
    """

    class Meta:
        model = User
        fields = ["email", "first_name", "last_name", "role", "is_active"]
        labels = {"is_active": "Account is active (may log in)"}

    def __init__(self, *args, acting_user, **kwargs):
        """Remember who is making the change (the logged-in administrator)."""
        super().__init__(*args, **kwargs)
        self.acting_user = acting_user

    def clean_email(self):
        """Refuse an email that a different account already uses.

        Left optional, because older accounts may have none.
        """
        email = self.cleaned_data["email"]
        if email and email_taken(email, exclude_pk=self.instance.pk):
            raise ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        """Stop the changes that could lock the shop out of /manage/."""
        cleaned = super().clean()
        role = cleaned.get("role")
        is_active = cleaned.get("is_active")
        # While cleaning, self.instance still holds the values stored in the
        # database; the new ones are copied onto it only afterwards.
        loses_admin = self.instance.is_administrator and (
            role != User.Role.ADMIN or not is_active
        )
        if self.instance.pk == self.acting_user.pk:
            if role != self.instance.role:
                self.add_error("role", "You cannot change your own role.")
            if not is_active:
                self.add_error("is_active", "You cannot deactivate your own account.")
        elif loses_admin and is_last_administrator(self.instance):
            raise ValidationError(
                "The last administrator cannot be demoted or deactivated."
            )
        return cleaned


class ReviewFilterForm(forms.Form):
    """The filters above the review list. Every field may be left empty."""

    HAS_TEXT_CHOICES = [("", "All ratings"), ("yes", "With text"), ("no", "Stars only")]

    # Only products that have at least one rating are worth offering.
    product = forms.ModelChoiceField(
        queryset=Product.objects.filter(ratings__isnull=False).distinct().order_by("name"),
        required=False,
        empty_label="All products",
    )
    has_text = forms.ChoiceField(
        choices=HAS_TEXT_CHOICES,
        required=False,
        label="Review text",
    )
