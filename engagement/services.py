"""Logging of what visitors look at and search for.

The catalogue pages call these two functions. The rows they store feed the
"popular" sort, the analytics dashboard and the recommendations.

Logging is a side job of the page. If it fails, the error goes to the server
log and the visitor still gets the page.
"""

import logging

from django.db import transaction

from .models import ProductView, SearchLog

# Errors go to the logger named "engagement.services".
logger = logging.getLogger(__name__)

# The longest search term we keep.
MAX_TERM_LENGTH = 100


def record_view(request, product) -> None:
    """Store one visit to the page of `product`.

    A logged-in visitor is stored as the user. An anonymous visitor is stored
    by the key of their session, so visits of one browser can be told apart.
    """
    try:
        if request.user.is_authenticated:
            who = {"user": request.user}
        else:
            # A visitor who has never stored anything has no session yet;
            # save() creates one and gives it a key. This stays outside the
            # atomic block below: a rollback there would delete the new
            # session row while the browser still gets its cookie.
            if not request.session.session_key:
                request.session.save()
            who = {"session_key": request.session.session_key}
        # atomic() wraps the insert in a savepoint: if the insert fails, only
        # it is rolled back and the rest of the request can still use the
        # database.
        with transaction.atomic():
            # **who passes either user=... or session_key=...
            ProductView.objects.create(product=product, **who)
    except Exception:
        # Any error at all: write it, with its traceback, to the server log.
        logger.exception("Could not record a view of product %s", product.pk)


def record_search(request, term: str, result_count: int) -> None:
    """Store one search and how many products it found.

    An empty term (or only spaces) is skipped. A long term is cut to
    MAX_TERM_LENGTH characters.
    """
    term = term.strip()[:MAX_TERM_LENGTH]
    if not term:
        return
    # SearchLog.user is empty for anonymous visitors.
    user = request.user if request.user.is_authenticated else None
    try:
        with transaction.atomic():
            SearchLog.objects.create(user=user, term=term, result_count=result_count)
    except Exception:
        logger.exception("Could not record a search")
