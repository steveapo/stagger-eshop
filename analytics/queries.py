"""The numbers shown on the administrator dashboard.

Every function takes the same three arguments:

    start, end   the period, as dates; both days are included
    category     a Category to narrow the figures to, or None for all

and returns a list of plain dictionaries (totals() returns one dictionary).

The database does all the counting: each function builds ONE query with
GROUP BY / SUM / COUNT through the ORM. Python never loops over orders or
products, so the cost does not grow with the number of rows fetched one by
one, and the same code runs on SQLite and on PostgreSQL.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import (
    Avg,
    Count,
    DecimalField,
    Exists,
    F,
    FloatField,
    OuterRef,
    Q,
    Sum,
)
from django.db.models.functions import Lower, TruncDate

from catalog.models import Product
from engagement.models import ProductView, Rating, SearchLog
from orders.models import Order, OrderItem

# No list on the dashboard is longer than this.
TOP = 10

# The money one order line brought in. It uses the price copied onto the line
# at checkout (price_snapshot), not Product.price: the product's price may
# have changed since, or the product may have been deleted, and neither must
# rewrite past revenue. Decimal times integer has no obvious result type, so
# output_field tells Django the answer is money with two decimals.
LINE_REVENUE = Sum(
    F("price_snapshot") * F("quantity"),
    output_field=DecimalField(max_digits=12, decimal_places=2),
)


def _in_period(field, start, end):
    """Filter arguments keeping rows whose `field` falls on start..end.

    The fields are date-times. "__date" compares only their date part, so a
    row from 23:59 on the end day is still inside: the end date is inclusive.
    """
    return {f"{field}__date__range": (start, end)}


def _in_category(path, category):
    """A condition keeping rows of `category` or of one of its sub-categories.

    `path` is how to reach the product's category from the model being
    queried, e.g. "product__category" from an order line. The category tree
    has two levels, so "is this category, or its parent is this category"
    covers every sub-category in one query. A deeper tree would need one
    more "__parent" step per level.
    """
    return Q(**{path: category}) | Q(**{f"{path}__parent": category})


def _sold_lines(start, end, category):
    """Order lines that count as sales in the period.

    Cancelled orders are left out: they brought no money. A line whose
    product was deleted (product is NULL) stays in when no category is
    chosen, because the line still holds what was sold and for how much.
    """
    lines = OrderItem.objects.filter(
        **_in_period("order__created_at", start, end)
    ).exclude(order__status=Order.Status.CANCELLED)
    if category is not None:
        lines = lines.filter(_in_category("product__category", category))
    return lines


def totals(start, end, category):
    """Number of orders and the revenue: {"orders": int, "revenue": Decimal}.

    Revenue is summed from the lines, not from Order.total, so that a
    category filter can count just that category's part of each order.
    """
    result = _sold_lines(start, end, category).aggregate(
        # Several lines belong to one order; distinct counts the order once.
        orders=Count("order", distinct=True),
        revenue=LINE_REVENUE,
    )
    # SUM over no rows is NULL (None); the dashboard wants a zero.
    return {"orders": result["orders"], "revenue": result["revenue"] or Decimal("0.00")}


def revenue_by_day(start, end, category):
    """Revenue of each day that had sales: [{"day": date, "revenue": Decimal}].

    Days are the points of a chart, not a ranking, so this list is not cut
    to TOP; the chosen period already limits its length.
    """
    return list(
        _sold_lines(start, end, category)
        # TruncDate drops the time; values("day") then groups by the day.
        .annotate(day=TruncDate("order__created_at"))
        .values("day")
        .annotate(revenue=LINE_REVENUE)
        .order_by("day")
    )


def top_selling(start, end, category):
    """Best sellers by units: [{"name": str, "units": int, "revenue": Decimal}].

    Lines are grouped by the product name saved on them, so a product that
    was deleted afterwards still appears under the name it was sold as.
    """
    return list(
        _sold_lines(start, end, category)
        .values(name=F("name_snapshot"))
        .annotate(units=Sum("quantity"), revenue=LINE_REVENUE)
        .order_by("-units", "name")[:TOP]
    )


def top_rated(start, end, category):
    """Best rated products: [{"name": str, "average": float, "ratings": int}].

    Counts the ratings given in the period. There is no minimum number of
    ratings (the shop is small, a minimum would empty the list); instead a
    tie on the average is won by the product with more ratings.
    """
    ratings = Rating.objects.filter(**_in_period("created_at", start, end))
    if category is not None:
        ratings = ratings.filter(_in_category("product__category", category))
    # Stars are a Decimal, so Avg would give a Decimal, which the dashboard's
    # JSON writes as text; output_field=FloatField() makes it a plain number.
    return list(
        ratings.values(name=F("product__name"))
        .annotate(average=Avg("stars", output_field=FloatField()), ratings=Count("id"))
        .order_by("-average", "-ratings", "name")[:TOP]
    )


def top_viewed_categories(start, end, category):
    """Categories by product page visits: [{"name": str, "views": int}].

    Each view is counted under the category its product is filed in. With a
    category chosen, the list shows that category and its sub-categories.
    """
    views = ProductView.objects.filter(**_in_period("viewed_at", start, end))
    if category is not None:
        views = views.filter(_in_category("product__category", category))
    return list(
        views.values(name=F("product__category__name"))
        .annotate(views=Count("id"))
        .order_by("-views", "name")[:TOP]
    )


def top_searches(start, end, category):
    """Most searched terms: [{"query": str, "searches": int}].

    Terms are lower-cased first so "Linear" and "linear" count together.
    A search is not tied to a category, so `category` is not used; it is
    accepted to keep the same arguments as the other functions.
    """
    return list(
        SearchLog.objects.filter(**_in_period("created_at", start, end))
        .values(query=Lower("term"))
        .annotate(searches=Count("id"))
        .order_by("-searches", "query")[:TOP]
    )


def unviewed_or_unsold_products(start, end, category):
    """Products nobody looked at or nobody bought in the period.

    Returns [{"name": str, "slug": str, "viewed": bool, "sold": bool}].
    Only active products are checked: hidden ones cannot be viewed anyway.
    """
    # Exists() becomes "EXISTS (SELECT ...)" inside the one products query:
    # true when at least one matching row exists. OuterRef("pk") is the
    # product of the outer row being tested.
    viewed = ProductView.objects.filter(
        product=OuterRef("pk"), **_in_period("viewed_at", start, end)
    )
    sold = _sold_lines(start, end, None).filter(product=OuterRef("pk"))

    products = Product.objects.active()
    if category is not None:
        products = products.filter(_in_category("category", category))
    return list(
        products.annotate(viewed=Exists(viewed), sold=Exists(sold))
        .filter(Q(viewed=False) | Q(sold=False))
        .values("name", "slug", "viewed", "sold")
        .order_by("name")[:TOP]
    )


def signups_by_day(start, end, category):
    """New accounts per day: [{"day": date, "signups": int}].

    An account has no category, so `category` is not used. Like
    revenue_by_day this is a chart series and is not cut to TOP.
    """
    return list(
        get_user_model()
        .objects.filter(**_in_period("date_joined", start, end))
        .annotate(day=TruncDate("date_joined"))
        .values("day")
        .annotate(signups=Count("id"))
        .order_by("day")
    )
