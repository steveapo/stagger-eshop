"""Forms of the accounts app: registration and profile editing."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

User = get_user_model()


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
