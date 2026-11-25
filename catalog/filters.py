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

from django.db.models import Q

from .models import Product

# A price: up to 6 digits, then optionally a dot and 1 or 2 digits.
# This also rejects "-5", "NaN" and "1e999", which Decimal() would accept.
PRICE_PATTERN = re.compile(r"\d{1,6}(\.\d{1,2})?")

# The longest search text we look for. A product name holds 200 characters
# at most, so a longer text could not match anything anyway.
MAX_SEARCH_LENGTH = 200

# Sort choice in the URL -> the model field to order by ("-" = descending).
SORT_FIELDS = {
    "price": "price",
    "-price": "-price",
    "newest": "-created_at",
}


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
    q = params.get("q", "").strip()[:MAX_SEARCH_LENGTH]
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

    # Colour is free text on the product, compared ignoring case.
    colour = params.get("colour", "").strip()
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

    # Sorting: by name unless the URL asks for one of SORT_FIELDS. The order
    # is always set here, because a queryset with with_rating() no longer
    # follows the model's default ordering. The id is the tie-breaker, so
    # two products with the same price always come in the same order and
    # the pages stay stable.
    sort_field = SORT_FIELDS.get(params.get("sort", ""), "name")
    return qs.order_by(sort_field, "pk")
