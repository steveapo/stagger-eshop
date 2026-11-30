"""Search, filters and sorting for product lists.

Everything a visitor types arrives as text in the query string, for example
/products/?q=alto&max_price=100&sort=price. apply_filters() reads those
values and narrows a product queryset with them.

Two safety rules hold for the whole file:
- Only the ORM builds the query (filter() and Q objects). Django sends the
  values to the database separately from the SQL text, so text such as
  "'; DROP TABLE--" is only ever compared, never run.
- A value that is not valid (a price of "abc", an unknown layout) is ignored,
  as if the visitor had not sent it. A bad link never breaks the page.
"""

import re
from decimal import Decimal

from django.db.models import Count, F, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce

from engagement.models import ProductView

from .models import Product

# A price: up to 6 digits, then optionally a dot and 1 or 2 digits.
# This also rejects "-5", "NaN" and "1e999", which Decimal() would accept.
PRICE_PATTERN = re.compile(r"\d{1,6}(\.\d{1,2})?")

# The longest search text we look for. A product name holds 200 characters
# at most, so a longer text could not match anything anyway.
MAX_SEARCH_LENGTH = 200

# Sort choice in the URL -> the model field to order by ("-" = descending).
# "rating" and "popular" need more than a field name; see apply_filters().
SORT_FIELDS = {
    "price": "price",
    "-price": "-price",
    "newest": "-created_at",
}


# The values accepted for ?min_rating=.
MIN_RATING_CHOICES = {"1", "2", "3", "4", "5"}


def with_rating_once(qs):
    """Make sure `qs` has avg_rating and rating_count, without adding them twice.

    The product list already calls with_rating() before apply_filters();
    Django raises an error if the same annotation name is added again.
    """
    if "avg_rating" in qs.query.annotations:
        return qs
    return qs.with_rating()


def parse_price(text):
    """Turn text such as "89.90" into a Decimal; return None if it is not a price."""
    text = text.strip()
    if PRICE_PATTERN.fullmatch(text):
        return Decimal(text)
    return None


def parse_ids(values):
    """Keep only the values that look like a database id; return them as ints.

    At most 9 digits: a longer number does not fit in the database's integer
    column and would raise an error instead of simply matching nothing.
    """
    return [int(value) for value in values if value.isdecimal() and len(value) <= 9]


def apply_filters(qs, params):
    """Narrow the product queryset `qs` using the query-string values `params`.

    `params` is request.GET (a QueryDict). The filters combine with AND:
    each one narrows the result of the one before. Returns a new queryset.
    """
    # Search text: matches inside the product name OR the brand name,
    # ignoring upper and lower case.
    # The null byte ("\x00") is removed first: PostgreSQL refuses any text
    # holding it, and the page would answer with a 500 instead of a list.
    q = params.get("q", "").replace("\x00", "").strip()[:MAX_SEARCH_LENGTH]
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(brand__name__icontains=q))

    # Brand: one or more ids (?brand=1&brand=3). getlist returns them all.
    brand_ids = parse_ids(params.getlist("brand"))
    if brand_ids:
        qs = qs.filter(brand_id__in=brand_ids)

    # Price range. gte and lte include the limits themselves.
    min_price = parse_price(params.get("min_price", ""))
    if min_price is not None:
        qs = qs.filter(price__gte=min_price)
    max_price = parse_price(params.get("max_price", ""))
    if max_price is not None:
        qs = qs.filter(price__lte=max_price)

    # Colour is free text on the product, compared ignoring case. It goes
    # to the database too, so the null byte is removed as for the search.
    colour = params.get("colour", "").replace("\x00", "").strip()
    if colour:
        qs = qs.filter(colour__iexact=colour)

    # Layout and switch type must be one of the model's choices.
    layout = params.get("layout", "")
    if layout in Product.Layout.values:
        qs = qs.filter(layout=layout)
    switch_type = params.get("switch_type", "")
    if switch_type in Product.SwitchType.values:
        qs = qs.filter(switch_type=switch_type)

    # The "in stock only" checkbox sends in_stock=1 when ticked.
    if params.get("in_stock") == "1":
        qs = qs.filter(stock__gt=0)

    # Minimum average rating: a whole number from 1 to 5 (?min_rating=4).
    # Products nobody rated have no average and are left out.
    min_rating = params.get("min_rating", "")
    if min_rating in MIN_RATING_CHOICES:
        qs = with_rating_once(qs).filter(avg_rating__gte=int(min_rating))

    # Sorting: by name unless the URL asks for something else. The order
    # is always set here, because a queryset with with_rating() no longer
    # follows the model's default ordering. The id is the tie-breaker, so
    # two products with the same price always come in the same order and
    # the pages stay stable.
    sort = params.get("sort", "")
    if sort == "rating":
        # Best average first. Unrated products have no average (NULL);
        # nulls_last puts them at the end instead of the start.
        qs = with_rating_once(qs)
        return qs.order_by(F("avg_rating").desc(nulls_last=True), "pk")
    if sort == "popular":
        # Most viewed first: one ProductView row is one visit to the page.
        #
        # The count is a subquery, not Count("views"). Count("views") would
        # JOIN the views table, and with_rating() already joins the ratings
        # table. Two joins give one row per (rating, view) pair: a product
        # with 2 ratings and 3 views becomes 6 rows, so rating_count would
        # say 6. A subquery is a separate small query run for each product
        # ("how many views have this product's id?"); it adds no rows, so
        # avg_rating and rating_count stay correct.
        views = (
            # OuterRef("pk") is the id of the product of the outer query.
            ProductView.objects.filter(product=OuterRef("pk"))
            # values + annotate = GROUP BY product: one row with the count.
            .values("product")
            .annotate(total=Count("pk"))
            .values("total")
        )
        # A product without views has no row in the subquery (NULL);
        # Coalesce turns that into 0.
        qs = qs.annotate(view_count=Coalesce(Subquery(views), 0))
        return qs.order_by("-view_count", "pk")
    return qs.order_by(SORT_FIELDS.get(sort, "name"), "pk")
