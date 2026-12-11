"""The personal dashboard at /dashboard/.

A customer sees what they did in the shop: every query of that part is
filtered by request.user. There is no user id in the address or in a form,
so nobody can ask for another person's dashboard.

Staff and administrators cannot shop (User.can_shop), so they have nothing
of their own to show. They get an overview of the shop instead: the
headline numbers, what needs doing, and, if they may manage accounts, the
users.
"""

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max
from django.shortcuts import render

from accounts.models import User
from analytics import queries
from analytics.views import DashboardView, read_filters
from backoffice.views import ReviewListView, UserListView
from catalog.models import Product
from engagement.models import Rating, WishlistItem
from orders.models import Order
from recommender.services import recommend

# How many rows the short lists show.
RECENT_VIEWS = 8
RECENT_ORDERS = 5
# The shop overview lists are as short as the order list.
OVERVIEW_ROWS = 5
# A product with this many units or fewer counts as running low.
LOW_STOCK = 5


# login_required sends an anonymous visitor to the login page and brings
# them back here afterwards (?next=/dashboard/).
@login_required
def dashboard(request):
    """A customer's views, ratings, orders, wishlist and suggestions; staff get the shop overview."""
    user = request.user
    if not user.can_shop:
        # None of the customer lists below means anything for staff, so
        # none of them is queried.
        return render(request, "accounts/dashboard.html", shop_overview(user))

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
    # Newest first is the Order model's own ordering.
    my_orders = Order.objects.filter(user=user)[:RECENT_ORDERS]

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


def shop_overview(user):
    """The context of the staff and administrator dashboard.

    The headline numbers come from the analytics queries, for the same
    default period the analytics page opens with (the last 30 days, every
    category). Who may follow a link, or see the users at all, is read from
    the views those links open: their allowed_roles is the one rule.
    """
    start, end, category = read_filters({})

    # Orders per status, all time. The status is what the database stores;
    # the finer steps of the delivery path (Order.stage) are worked out
    # from the clock and cannot be counted in SQL.
    per_status = dict(
        Order.objects.values_list("status").annotate(count=Count("pk")).order_by()
    )
    by_status = [
        {"label": label, "count": per_status.get(value, 0)}
        for value, label in Order.Status.choices
    ]

    context = {
        "period_start": start,
        "period_end": end,
        "totals": queries.totals(start, end, category),
        "by_status": by_status,
        # select_related: the customer's name in the same query.
        "pending_orders": list(
            Order.objects.filter(status=Order.Status.PENDING)
            .select_related("user")[:OVERVIEW_ROWS]
        ),
        "pending_count": per_status.get(Order.Status.PENDING, 0),
        "latest_orders": list(Order.objects.select_related("user")[:OVERVIEW_ROWS]),
        # Out of stock first, then the fewest units left.
        "low_stock": list(
            Product.objects.filter(stock__lte=LOW_STOCK).order_by("stock", "name")[
                :OVERVIEW_ROWS
            ]
        ),
        "latest_reviews": list(
            Rating.objects.select_related("user", "product").order_by(
                "-created_at", "-pk"
            )[:OVERVIEW_ROWS]
        ),
        "low_stock_limit": LOW_STOCK,
        "can_see_analytics": user.role in DashboardView.allowed_roles,
        "can_moderate": user.role in ReviewListView.allowed_roles,
        "can_manage_users": user.role in UserListView.allowed_roles,
    }

    if context["can_manage_users"]:
        per_role = dict(
            User.objects.values_list("role").annotate(count=Count("pk")).order_by()
        )
        context["by_role"] = [
            {"label": label, "count": per_role.get(value, 0)}
            for value, label in User.Role.choices
        ]
        context["latest_signups"] = list(User.objects.order_by("-date_joined")[:OVERVIEW_ROWS])
    return context
