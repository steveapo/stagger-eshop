"""The personal dashboard at /dashboard/.

A customer sees what they did in the shop: every query of that part is
filtered by request.user. There is no user id in the address or in a form,
so nobody can ask for another person's dashboard.

Staff and administrators cannot shop (User.can_shop), so they have no
orders, wishlist or ratings. They get an overview of the shop instead: the
headline numbers, what needs doing, and, if they may manage accounts, the
users. Their own recently viewed products stay, filtered by request.user
as above.
"""

from datetime import timedelta
from decimal import Decimal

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
        # Orders, ratings, wishlist and suggestions mean nothing for staff,
        # so none of them is queried; the overview has their recent views.
        return render(request, "accounts/dashboard.html", shop_overview(user))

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
        "recent_views": recent_views(user),
        "my_ratings": list(my_ratings),
        "my_orders": list(my_orders),
        "wishlist": list(wishlist),
        "recommended": recommend(user),
    }
    return render(request, "accounts/dashboard.html", context)


def recent_views(user):
    """The last products `user` viewed, each one once, newest first.

    A product viewed five times has five ProductView rows; grouping by
    product and taking Max (the latest visit) leaves one row per product to
    sort by. Customers and staff both get this panel.
    """
    return list(
        Product.objects.filter(views__user=user)
        .annotate(last_viewed=Max("views__viewed_at"))
        .order_by("-last_viewed")[:RECENT_VIEWS]
    )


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
    # key names the colour of the status in the chart (--chart-<key>).
    by_status = [
        {"key": value, "label": label, "count": per_status.get(value, 0)}
        for value, label in Order.Status.choices
    ]

    revenue = every_day(
        queries.revenue_by_day(start, end, category), "revenue", start, end, Decimal("0")
    )
    best = max(revenue, key=lambda row: row["revenue"])

    # What the charts draw, handed to static/js/overview.js through
    # json_script (a JSON block the browser never runs, so the CSP holds).
    # Money is sent as text with two decimals, as the analytics API does.
    chart_data = {
        "days": [short_day(row["day"]) for row in revenue],
        "revenue": [f"{row['revenue']:.2f}" for row in revenue],
        "status": by_status,
    }

    context = {
        "period_start": start,
        "period_end": end,
        "totals": queries.totals(start, end, category),
        # The chart's text alternative: the best day, if anything sold.
        "best_day": best if best["revenue"] else None,
        "by_status": by_status,
        "orders_count": sum(row["count"] for row in by_status),
        "chart_data": chart_data,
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
        # Their own activity: the one personal panel staff keep.
        "recent_views": recent_views(user),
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
        signups = every_day(queries.signups_by_day(start, end, category), "signups", start, end, 0)
        chart_data["signups"] = [row["signups"] for row in signups]
        context["signups_total"] = sum(chart_data["signups"])
    return context


def every_day(rows, field, start, end, zero):
    """A daily series from start to end, with `zero` on days without rows.

    The analytics queries return only the days that had something. A chart
    of them would join 3 Dec straight to 9 Dec; filling the gaps keeps the
    days evenly spaced and shows the quiet days as zero.
    """
    found = {row["day"]: row[field] for row in rows}
    days = (start + timedelta(days=n) for n in range((end - start).days + 1))
    return [{"day": day, field: found.get(day, zero)} for day in days]


def short_day(day):
    """A chart label such as "5 Dec" (no leading zero on any platform)."""
    return f"{day.day} {day:%b}"
