"""Shows the user model in Django's built-in admin site."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    """Django's own user admin, with our extra fields added to the edit page."""

    list_display = ("username", "email", "role", "is_active")
    list_filter = ("role", "is_active")
    # fieldsets is a tuple of (section title, options); we append one section.
    fieldsets = DjangoUserAdmin.fieldsets + (
        (
            "Shop profile",
            {"fields": ("role", "avatar", "phone", "address_line", "city", "postcode")},
        ),
    )
