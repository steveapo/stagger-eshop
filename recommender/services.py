"""Product suggestions: recommend() picks products a person may like.

Every product that can be bought gets three numbers, called signals:

  co_view     How many other shoppers who viewed something this person viewed
              also viewed this product. Only products the person has not
              viewed yet get this signal.
  affinity    How well the product fits the person's taste, from 0 to 4.
              One point each when it has a switch type, a layout or a brand
              of a product the person rated 4 or 5 stars, and one point when
              its name or brand contains one of the person's recent searches.
  popularity  How many times the product page was viewed, by anybody.

The signals are on different scales (popularity can be in the hundreds,
affinity is at most 4), so each one is first divided by the highest value it
has among the candidates. That turns it into a number from 0 to 1. Then:

  score = 3 * co_view + 2 * affinity + 1 * popularity      (see WEIGHTS)

The best score is 6. Products are sorted by score, highest first.

A worked example. Maria viewed board A. Nikos and Eleni viewed A too.

  product   co_view      affinity   popularity
  B         2 shoppers   1 point    10 views
  C         1 shopper    2 points    4 views
  D         0            0          40 views

The highest values are 2, 2 and 40, so:

  B = 3 * 2/2 + 2 * 1/2 + 1 * 10/40 = 3 + 1 + 0.25 = 4.25
  C = 3 * 1/2 + 2 * 2/2 + 1 *  4/40 = 1.5 + 2 + 0.1 = 3.6
  D = 3 * 0   + 2 * 0   + 1 * 40/40 = 1

Maria is shown B, then C, then D. A product that only "everybody looks at"
(D) comes after the ones chosen for her.

Never suggested: inactive products, products out of stock, products the
person already bought and the product whose page they are looking at.

A visitor who is not logged in has no history, so co_view and affinity are 0
and the ranking is the popularity ranking. The same happens for a new user.
"""

from django.db.models import Case, Count, IntegerField, Q, Value, When

from catalog.models import Product
from engagement.models import ProductView, Rating, SearchLog
from orders.models import OrderItem

# How much each signal counts in the final score.
WEIGHTS = {"co_view": 3, "affinity": 2, "popularity": 1}

# The database returns the best 16 products of each signal, so at most
# 3 x 16 = 48 rows are scored and sorted in Python, however big the shop is.
CANDIDATES_PER_SIGNAL = 16

# Only the last few searches say what the person wants right now.
RECENT_SEARCHES = 5

# A rating of 4 or 5 stars means "I like this".
LIKED_STARS = 4


def _one_point_if(condition):
    """SQL expression: 1 for a product that meets the condition, else 0."""
    return Case(When(condition, then=1), default=0, output_field=IntegerField())


def _co_view(user):
    """Expression: how many like-minded shoppers viewed a product.

    Like-minded shoppers ("peers") are the other users who viewed at least
    one product this user viewed. Both lists stay inside the database as
    sub-queries; nothing is loaded into Python here.
    """
    viewed = ProductView.objects.filter(user=user).values("product")
    peers = (
        ProductView.objects.filter(product__in=viewed, user__isnull=False)
        .exclude(user=user)
        .values("user")
    )
    # distinct: a peer who opened the page five times still counts once.
    # ~Q(...) means "not": products the user already viewed score 0.
    return Count(
        "views__user",
        distinct=True,
        filter=Q(views__user__in=peers) & ~Q(pk__in=viewed),
    )


def _affinity(user):
    """Expression: 0 to 4 points for matching the user's ratings and searches."""
    # One query: the traits of every product the user rated 4 or 5.
    liked = Rating.objects.filter(user=user, stars__gte=LIKED_STARS).values_list(
        "product__switch_type", "product__layout", "product__brand_id"
    )
    # Sets drop duplicates; "" is removed because a blank trait (keycaps have
    # no switch type) must not match every other blank one.
    switch_types = {row[0] for row in liked} - {""}
    layouts = {row[1] for row in liked} - {""}
    brands = {row[2] for row in liked}
    # One query: the user's latest search terms.
    terms = SearchLog.objects.filter(user=user).order_by("-created_at")
    terms = list(terms.values_list("term", flat=True)[:RECENT_SEARCHES])

    points = Value(0)
    if switch_types:
        points += _one_point_if(Q(switch_type__in=switch_types))
    if layouts:
        points += _one_point_if(Q(layout__in=layouts))
    if brands:
        points += _one_point_if(Q(brand__in=brands))
    if terms:
        # "|" means OR: any term, found in the product name or the brand name.
        matches_search = Q()
        for term in terms:
            matches_search |= Q(name__icontains=term) | Q(brand__name__icontains=term)
        points += _one_point_if(matches_search)
    return points


def recommend(user, limit: int = 6, exclude_product: Product | None = None) -> list[Product]:
    """Return up to `limit` products for `user`, best first.

    `user` may be anonymous. `exclude_product` is the product whose page is
    open, so that it is not suggested next to itself. The module docstring
    explains the score.
    """
    # Only products that can be bought right now.
    candidates = Product.objects.active().filter(stock__gt=0)
    if exclude_product is not None:
        candidates = candidates.exclude(pk=exclude_product.pk)

    if user is not None and user.is_authenticated:
        # Leave out what the user already bought. product__isnull=False
        # skips order lines whose product was deleted: a NULL in the list
        # would make SQL's "NOT IN" reject every product.
        bought = OrderItem.objects.filter(
            order__user=user, product__isnull=False
        ).values("product")
        candidates = candidates.exclude(pk__in=bought)
        signals = {
            "co_view": _co_view(user),
            "affinity": _affinity(user),
            "popularity": Count("views"),
        }
        ranked_by = list(WEIGHTS)  # one top list per signal
    else:
        # No history: the two personal signals are 0 for every product.
        signals = {
            "co_view": Value(0),
            "affinity": Value(0),
            "popularity": Count("views"),
        }
        ranked_by = ["popularity"]

    # Every row now carries its three numbers: product.co_view, product.affinity
    # and product.popularity.
    scored = candidates.annotate(**signals)

    # One query per signal: its best products. A product that is in more
    # than one top list is stored once, under its id.
    rows = {}
    for signal in ranked_by:
        best = scored.filter(**{f"{signal}__gt": 0}).order_by(f"-{signal}", "name")
        for product in best[:CANDIDATES_PER_SIGNAL]:
            rows[product.pk] = product
    if not rows:
        return []

    # The highest value of each signal, used to bring it to the 0..1 scale.
    # "or 1" avoids dividing by zero when a signal is 0 everywhere.
    highest = {
        signal: max(getattr(product, signal) for product in rows.values()) or 1
        for signal in WEIGHTS
    }

    def score(product):
        """The weighted sum of the product's three signals."""
        return sum(
            weight * getattr(product, signal) / highest[signal]
            for signal, weight in WEIGHTS.items()
        )

    # Highest score first; equal scores are ordered by name so the result
    # is the same every time.
    ranked = sorted(rows.values(), key=lambda product: (-score(product), product.name))
    return ranked[:limit]
