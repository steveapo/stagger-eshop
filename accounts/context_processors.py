"""Values every template gets (see TEMPLATES in stagger/settings.py)."""


def shopping(request):
    """cannot_shop: True for a logged-in staff or administrator account.

    The templates hide the cart, the order links and the Add to cart
    buttons when it is True. It is False for an anonymous visitor, who
    sees them and is asked to log in, and False when a template is
    rendered without a request, so the buttons show by default; the
    views refuse staff anyway (accounts.mixins.ShopperRequiredMixin).
    """
    user = getattr(request, "user", None)
    return {"cannot_shop": bool(user and user.is_authenticated and not user.can_shop)}
