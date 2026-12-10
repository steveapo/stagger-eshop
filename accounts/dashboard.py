"""The personal dashboard: what the logged-in person did in the shop.

Every query below is filtered by request.user. There is no user id in the
address or in a form, so nobody can ask for another person's dashboard.
"""

from django.contrib.auth.decorators import login_required
from django.db.models import Max
from django.shortcuts import render

from catalog.models import Product
from engagement.models import Rating, WishlistItem
from orders.models import Order
from recommender.services import recommend

# How many rows the short lists show.
RECENT_VIEWS = 8
RECENT_ORDERS = 5


# login_required sends an anonymous visitor to the login page and brings
# them back here afterwards (?next=/dashboard/).
@login_required
def dashboard(request):
    """Show the person's recent views, ratings, orders, wishlist and suggestions."""
    user = request.user

    # The last products the person viewed, each one once. A product viewed
    # five times has five ProductView rows; grouping by product and taking
    # Max (the latest visit) leaves one row per product to sort by.
    recent_views = (
        Product.objects.filter(views__user=user)
        .annotate(last_viewed=Max("views__viewed_at"))
        .order_by("-last_viewed")[:RECENT_VIEWS]
    )

    # select_related fetches each product in the same query as its rating or
    # wishlist row, so the template does not ask the database once per line.
    my_ratings = Rating.objects.filter(user=user).select_related("product")
    wishlist = (
        WishlistItem.objects.filter(user=user)
        .select_related("product")
        .order_by("product__name")
    )
    # Newest first is the Order model's own ordering. Staff and
    # administrators cannot order: no block, so no query.
    my_orders = Order.objects.filter(user=user)[:RECENT_ORDERS] if user.can_shop else []

    context = {
        # list() runs each query once, here, instead of every time the
        # template touches the variable.
        "recent_views": list(recent_views),
        "my_ratings": list(my_ratings),
        "my_orders": list(my_orders),
        "wishlist": list(wishlist),
        "recommended": recommend(user),
    }
    return render(request, "accounts/dashboard.html", context)
