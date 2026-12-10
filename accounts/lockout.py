"""Login lockout: too many wrong passwords for a username close the login.

Failed logins are counted per typed username in the LoginAttempt table.
The site login (/accounts/login/) and the admin login (/admin/login/) both
use a form from this file, so one rule covers both.
"""

from datetime import timedelta

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AuthenticationForm
from django.utils import timezone

from .models import LoginAttempt

# The two limits of the lockout. Change them here only.
MAX_FAILED_LOGINS = 5
LOCKOUT_TIME = timedelta(minutes=15)

# The same text for real and unknown usernames, so it gives nothing away.
LOCKED_MESSAGE = (
    "Too many failed login attempts for this username. "
    "Please wait 15 minutes and try again."
)


def is_locked(username):
    """Return True if this username reached the limit less than 15 minutes ago."""
    return LoginAttempt.objects.filter(
        username=username.lower(),
        failures__gte=MAX_FAILED_LOGINS,
        last_failure__gt=timezone.now() - LOCKOUT_TIME,
    ).exists()


def record_failure(username):
    """Add one failed login for this username.

    If the previous failure is older than 15 minutes the count starts
    again from zero, so only recent failures add up to a lock.
    """
    now = timezone.now()
    attempt, created = LoginAttempt.objects.get_or_create(
        username=username.lower(), defaults={"last_failure": now}
    )
    if attempt.last_failure < now - LOCKOUT_TIME:
        attempt.failures = 0
    attempt.failures += 1
    attempt.last_failure = now
    attempt.save()


def clear_failures(username):
    """Forget the failed logins of this username (after a correct login)."""
    LoginAttempt.objects.filter(username=username.lower()).delete()


class LockoutMixin:
    """Adds the lockout to a Django login form.

    clean() of the login form is where Django checks the password, so the
    lock is checked just before it and the result is counted just after.
    """

    def clean(self):
        """Refuse a locked username, otherwise count how the login went."""
        username = self.cleaned_data.get("username")
        if not username:
            # Empty or too long: the field itself already reported an error.
            return super().clean()
        if is_locked(username):
            # Raised before the password is looked at, so even the right
            # password is refused while the lock lasts.
            raise forms.ValidationError(LOCKED_MESSAGE)
        try:
            cleaned_data = super().clean()
        except forms.ValidationError:
            record_failure(username)
            raise
        # get_user() is set only after a correct password. A form sent with
        # no password must not wipe the count.
        if self.get_user() is not None:
            clear_failures(username)
        return cleaned_data


# Django's own text says both fields "may be" case-sensitive. Here they are:
# login matches the username exactly, and passwords always match exactly.
INVALID_LOGIN_MESSAGE = "Wrong username or password. Both are case-sensitive."
ADMIN_INVALID_LOGIN_MESSAGE = (
    "Wrong username or password for a staff account. Both are case-sensitive."
)


class LoginForm(LockoutMixin, AuthenticationForm):
    """The site login form with the lockout."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": INVALID_LOGIN_MESSAGE,
    }


class AdminLoginForm(LockoutMixin, AdminAuthenticationForm):
    """The /admin/ login form with the lockout."""

    error_messages = {
        **AdminAuthenticationForm.error_messages,
        "invalid_login": ADMIN_INVALID_LOGIN_MESSAGE,
    }
