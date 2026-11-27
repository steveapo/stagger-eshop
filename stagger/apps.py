"""App configuration that swaps Django's admin site for our own."""

from django.contrib.admin.apps import AdminConfig


class StaggerAdminConfig(AdminConfig):
    """The admin app, with `admin.site` built from our class.

    settings.INSTALLED_APPS lists this class instead of
    "django.contrib.admin". Every `admin.site.register(...)` and
    `admin.site.urls` in the project then uses StaggerAdminSite without
    any other file having to change.
    """

    default_site = "stagger.admin.StaggerAdminSite"
