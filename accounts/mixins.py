"""Role checks for class-based views.

Put one of these mixins first in a view's parent list to say who may open it:

    class ProductCreateView(StaffRequiredMixin, CreateView): ...
"""

from django.contrib.auth.mixins import AccessMixin
from django.core.exceptions import PermissionDenied

from accounts.models import User


class RoleRequiredMixin(AccessMixin):
    """Let a request through only if the user's role is in allowed_roles.

    The rule: access is decided by the role field only. Django's own
    is_staff and is_superuser flags are ignored, so a superuser whose role
    is still "user" is refused like any other customer.

    - Not logged in: redirect to LOGIN_URL with ?next= pointing back here.
    - Logged in with the wrong role: PermissionDenied, shown as the 403 page.

    A deactivated account (is_active off) counts as not logged in: Django
    itself stops loading such a user from the session.
    """

    # Subclasses list the roles that may open the view. Empty means nobody.
    allowed_roles: set[str] = set()

    def dispatch(self, request, *args, **kwargs):
        """Check the user before any get() or post() code of the view runs."""
        if not request.user.is_authenticated:
            # AccessMixin builds the redirect to the login page for us.
            return self.handle_no_permission()
        if request.user.role not in self.allowed_roles:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class StaffRequiredMixin(RoleRequiredMixin):
    """For catalogue management pages: privileged users and administrators."""

    allowed_roles = {User.Role.PRIVILEGED, User.Role.ADMIN}


class AdministratorRequiredMixin(RoleRequiredMixin):
    """For pages only the shop owner may open, such as user management."""

    allowed_roles = {User.Role.ADMIN}
