"""The administrator dashboard page and the JSON endpoint that feeds it."""

from datetime import date, timedelta
from decimal import Decimal

from django.core.serializers.json import DjangoJSONEncoder
from django.http import JsonResponse
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from accounts.mixins import AdministratorRequiredMixin
from catalog.models import Category

from . import queries

# How far back the dashboard looks when no usable dates are given.
DEFAULT_DAYS = 30


class StatsEncoder(DjangoJSONEncoder):
    """Decides how values JSON does not know are written.

    The parent class already writes a date as ISO text ("2026-03-05").
    Money (Decimal) is written here as text with exactly two decimals,
    "129.90". Text on purpose: a JSON number is a float and could show
    129.9 or pick up a rounding error. Two decimals on purpose: SQLite has
    no decimal type and returns a computed sum as 129.900000000000, while
    PostgreSQL returns 129.90; formatting here makes both look the same.
    """

    def default(self, value):
        """Called by the encoder for each value it cannot write itself."""
        if isinstance(value, Decimal):
            return f"{value:.2f}"
        return super().default(value)


def parse_date(text):
    """Turn "YYYY-MM-DD" into a date; anything else gives None."""
    try:
        return date.fromisoformat(text)
    except ValueError:
        # Covers "abc", "2026-13-40" and the empty string.
        return None


def read_filters(params):
    """Read from, to and category out of the query string.

    The values come from the address bar, so nothing is trusted: a date that
    cannot be read falls back to the default period (the last 30 days),
    reversed dates are swapped, and an unknown category means "all".
    Returns (start, end, category).
    """
    end = parse_date(params.get("to", "")) or timezone.localdate()
    try:
        start = parse_date(params.get("from", "")) or end - timedelta(days=DEFAULT_DAYS)
    except OverflowError:
        # "to" was a real date within 30 days of year 1 (?to=0001-01-05), so
        # the subtraction left the calendar. Use the default period instead.
        end = timezone.localdate()
        start = end - timedelta(days=DEFAULT_DAYS)
    if start > end:
        start, end = end, start
    # first() gives None when no category has that slug.
    category = Category.objects.filter(slug=params.get("category", "")).first()
    return start, end, category


class StatsApiView(AdministratorRequiredMixin, View):
    """GET /dashboard/admin/api/stats/?from=&to=&category= as JSON."""

    def get(self, request):
        """Run every query for the chosen period and category."""
        filters = read_filters(request.GET)
        return JsonResponse(
            {
                "totals": queries.totals(*filters),
                "revenue_by_day": queries.revenue_by_day(*filters),
                "top_selling": queries.top_selling(*filters),
                "top_rated": queries.top_rated(*filters),
                "top_categories": queries.top_viewed_categories(*filters),
                "top_searches": queries.top_searches(*filters),
                "inactive_products": queries.unviewed_or_unsold_products(*filters),
                "signups_by_day": queries.signups_by_day(*filters),
            },
            encoder=StatsEncoder,
        )


class DashboardView(AdministratorRequiredMixin, TemplateView):
    """The page itself: a filter form and empty charts and tables.

    The numbers are not in the HTML; static/js/analytics.js asks
    StatsApiView for them and fills the page.
    """

    template_name = "analytics/dashboard.html"

    def get_context_data(self, **kwargs):
        """Give the form its starting dates and the list of categories."""
        context = super().get_context_data(**kwargs)
        start, end, category = read_filters(self.request.GET)
        context["start"] = start
        context["end"] = end
        context["selected_category"] = category
        context["categories"] = Category.objects.all()
        return context
