"""Endpoints the product page calls in the background: rate and wishlist.

Both are called by static/js/engagement.js with fetch(), so they answer with
JSON, never with an HTML page:
- 200 with the new state when it worked
- 400 {"error": ...} when the input is not valid
- 401 {"error": ...} when the visitor is not logged in
- 404 {"error": ...} when the product does not exist or is hidden

Both accept POST only, and Django's CSRF check stays on: the script sends
the page's token in the X-CSRFToken header.
"""

import json

from django.db.models import Avg, Count
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from catalog.models import Product

from .models import Rating, WishlistItem

# The longest review we accept, in characters.
MAX_REVIEW_LENGTH = 2000


def error(message, status):
    """Build the JSON answer for a request we refuse."""
    return JsonResponse({"error": message}, status=status)


def find_product(request, slug):
    """Return (product, None), or (None, error answer) if the request must stop.

    login_required and get_object_or_404 are not used here: they answer with
    a redirect to the login page and an HTML 404 page, and the script needs
    JSON it can read.
    """
    if not request.user.is_authenticated:
        return None, error("Log in first.", 401)
    product = Product.objects.active().filter(slug=slug).first()
    if product is None:
        return None, error("Product not found.", 404)
    return product, None


@require_POST  # any other method (GET, PUT...) gets 405 Method Not Allowed
def rate_product(request, slug):
    """Save the user's rating of a product; answer with the new average.

    Expects a JSON body such as {"stars": 4, "review": "Nice."}; the review
    is optional. Answers {"average": 4.5, "count": 2}.
    """
    product, refusal = find_product(request, slug)
    if refusal:
        return refusal

    # The body is whatever the browser sent. json.loads raises ValueError
    # for text that is not JSON and for bytes that are not text. It raises
    # RecursionError for a body nested too deep to read, such as 100,000
    # opening brackets: each bracket is one more nested call in the reader.
    try:
        data = json.loads(request.body)
    except (ValueError, RecursionError):
        return error("The request body must be JSON.", 400)
    # Valid JSON can still be a list or a number; we need an object.
    if not isinstance(data, dict):
        return error("The request body must be a JSON object.", 400)

    stars = data.get("stars")
    # type() instead of isinstance(): True is an int for isinstance, and
    # 4.5 or "4" must not pass either.
    if type(stars) is not int or not 1 <= stars <= 5:
        return error("Stars must be a whole number from 1 to 5.", 400)

    review = data.get("review", "")
    if not isinstance(review, str) or len(review) > MAX_REVIEW_LENGTH:
        return error(
            f"The review must be text of at most {MAX_REVIEW_LENGTH} characters.", 400
        )
    # The null byte (written "\u0000" in JSON) is not something a person
    # types. PostgreSQL refuses to store text holding it, so the save below
    # would end in a 500; we refuse it here with a clear answer instead.
    if "\x00" in review:
        return error("The review holds a character that is not allowed.", 400)

    # One rating per user per product: change the existing row if there is
    # one, otherwise create it. The first two arguments find the row, the
    # defaults are the values to write.
    Rating.objects.update_or_create(
        user=request.user,
        product=product,
        defaults={"stars": stars, "review": review.strip()},
    )

    # aggregate() computes over all ratings of the product in one query.
    totals = product.ratings.aggregate(average=Avg("stars"), count=Count("pk"))
    return JsonResponse(
        {"average": round(float(totals["average"]), 2), "count": totals["count"]}
    )


@require_POST
def toggle_wishlist(request, slug):
    """Add the product to the user's wishlist, or remove it if it is there.

    Needs no body. Answers {"in_wishlist": true} or {"in_wishlist": false}.
    """
    product, refusal = find_product(request, slug)
    if refusal:
        return refusal

    # get_or_create returns the row and whether it had to create it.
    item, created = WishlistItem.objects.get_or_create(
        user=request.user, product=product
    )
    if not created:
        # It was already on the wishlist, so this click takes it off.
        item.delete()
    return JsonResponse({"in_wishlist": created})
