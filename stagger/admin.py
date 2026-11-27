"""Django's built-in admin site, with the shop's role rule added to its gate."""

from django.contrib import admin

from accounts.lockout import AdminLoginForm


class StaggerAdminSite(admin.AdminSite):
    """The /admin/ site, open only to accounts with the administrator role.

    Django's own gate asks for two flags on the account: is_active and
    is_staff. A superuser (is_superuser) then passes every permission check
    inside. Those flags know nothing about the shop's role field, so an
    account made with `createsuperuser` (role "user") could walk in and
    edit any account there, its own role included.

    Everywhere else in the shop the role decides what somebody may do, so
    it must decide here too: is_superuser alone opens nothing. An account
    needs Django's flags and the administrator role.
    """

    # The admin login form with the same lockout as the site login.
    login_form = AdminLoginForm

    def has_permission(self, request):
        """Django's check (active and is_staff) plus the administrator role."""
        # The first half fails for anonymous visitors, so the second half
        # only ever runs for a logged-in accounts.User.
        return super().has_permission(request) and request.user.is_administrator
