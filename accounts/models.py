"""The shop's user model: Django's user plus a role and contact details."""

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """A person with an account.

    AbstractUser already gives us username, password, email, first and last
    name. We add the role that decides what the person may do in the shop,
    and the details the profile and checkout pages show.
    """

    class Role(models.TextChoices):
        """The three kinds of account. The first value is what the database stores."""

        USER = "user", "User"
        PRIVILEGED = "privileged", "Privileged user"
        ADMIN = "admin", "Administrator"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.USER)
    # max_length=255: on the live site the stored value is a full Blob URL,
    # which is longer than the default 100 characters.
    avatar = models.ImageField(upload_to="avatars/", max_length=255, null=True, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address_line = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    postcode = models.CharField(max_length=20, blank=True)

    @property
    def is_administrator(self):
        """True for the shop owner role."""
        return self.role == self.Role.ADMIN

    @property
    def is_staff_role(self):
        """True for anyone who may edit the catalogue: privileged or administrator."""
        return self.role in (self.Role.PRIVILEGED, self.Role.ADMIN)
