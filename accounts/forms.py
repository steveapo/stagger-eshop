"""Forms of the accounts app: registration and profile editing."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.files.uploadedfile import UploadedFile

# The check product pictures go through, so both uploads follow one rule.
# backoffice.forms imports accounts.models, never this file, so the two
# modules do not import each other in a circle.
from backoffice.forms import check_image_upload

User = get_user_model()

# Largest avatar we accept: 4 MB. The live host refuses request bodies over
# about 4.5 MB, so a bigger file would fail there with no helpful message.
MAX_AVATAR_BYTES = 4 * 1024 * 1024


def email_in_use(email, exclude_pk=None):
    """Return True if another account already has this email.

    The comparison ignores letter case ("A@x.com" equals "a@x.com").
    exclude_pk is the id of the account being edited, so that a person
    keeping their own email is not told it is taken.
    """
    matches = User.objects.filter(email__iexact=email)
    if exclude_pk is not None:
        matches = matches.exclude(pk=exclude_pk)
    return matches.exists()


class RegistrationForm(UserCreationForm):
    """Sign-up form: username, email, name and the password typed twice.

    UserCreationForm already checks that the username is free, that the two
    passwords match and that the password passes AUTH_PASSWORD_VALIDATORS.
    We add the email and the name, and make all three required.
    """

    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)

    class Meta:
        """Which model to create and exactly which fields the visitor may fill in."""

        model = User
        # Listed one by one on purpose. role, is_staff and is_superuser are
        # not here, so values for them in the POST are simply never read.
        # password1 and password2 are declared by UserCreationForm itself.
        fields = ["username", "email", "first_name", "last_name"]

    def clean_email(self):
        """Refuse an email that another account already uses."""
        email = self.cleaned_data["email"]
        if email_in_use(email):
            raise forms.ValidationError("An account with this email already exists.")
        return email


class ProfileForm(forms.ModelForm):
    """Lets a logged-in person edit their own name, contact details and avatar."""

    email = forms.EmailField(required=True)

    class Meta:
        """Which model to edit and exactly which fields the person may change."""

        model = User
        # Listed one by one on purpose: username, role, is_staff and
        # is_superuser are not here, so this form can never change them.
        fields = [
            "first_name",
            "last_name",
            "email",
            "phone",
            "address_line",
            "city",
            "postcode",
            "avatar",
        ]
        widgets = {
            # A hint for the browser's file picker only; the real check is
            # done on the server by ImageField and clean_avatar below.
            "avatar": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }
        help_texts = {
            "avatar": "Optional. A JPEG, PNG or WebP image of at most 4 MB.",
        }

    def clean_email(self):
        """Refuse an email that a different account already uses."""
        email = self.cleaned_data["email"]
        # self.instance is the user being edited; their own email is allowed.
        if email_in_use(email, exclude_pk=self.instance.pk):
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_avatar(self):
        """Refuse an avatar that is too large or not a JPEG, PNG or WebP.

        By the time this runs, ImageField has already opened the file with
        Pillow and rejected anything that is not a real image. Pillow reads
        many more formats (GIF, BMP, TIFF...), so the format itself is
        checked by check_image_upload, the same check as product pictures.
        """
        avatar = self.cleaned_data.get("avatar")
        # Only a file sent with this request is checked. The value can also
        # be the avatar already stored (nothing new chosen) or False (the
        # "clear" box was ticked), and neither needs a size check.
        if isinstance(avatar, UploadedFile) and avatar.size > MAX_AVATAR_BYTES:
            raise forms.ValidationError("The image is too large. The limit is 4 MB.")
        # A stored avatar or False passes through this check unchanged.
        return check_image_upload(avatar)
