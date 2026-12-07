"""Pages of the catalogue: the product lists and the product page."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.views.generic import DetailView, ListView, TemplateView

from engagement.models import Rating, WishlistItem
from engagement.services import record_search, record_view
from recommender.services import recommend

from .filters import apply_filters
from .models import Brand, Category, Product


# The isometric drawing in the head of each top-level category page, as
# (file in static/, width, height). The width and height are the drawing's
# own, so the browser keeps its space before the file arrives. A category
# not listed here (one an admin adds later) gets DEFAULT_SCENE.
SCENES = {
    "keyboards": ("img/keyboard-60.svg", 570, 381),
    "keycaps": ("img/keycap.svg", 60, 49),
    "accessories": ("img/cable.svg", 84, 54),
}
DEFAULT_SCENE = ("img/switch.svg", 82, 73)

# How many written reviews the product page shows; the rest fold away
# behind "Show more".
REVIEWS_SHOWN = 5


def category_scene(category):
    """The scene of a top-level category: a dict with src, width and height."""
    src, width, height = SCENES.get(category.slug, DEFAULT_SCENE)
    return {"src": src, "width": width, "height": height}


class HomeView(TemplateView):
    """The home page at "/": the introduction and the isometric keyboard.

    The page shows no products yet, so the view only names its template.
    """

    template_name = "catalog/home.html"


class ProductListView(ListView):
    """A page of products: all of them, or those of one category.

    Serves both /products/ and /category/<slug>/. The search text and the
    filters come from the query string and are applied by apply_filters().
    """

    template_name = "catalog/product_list.html"
    context_object_name = "products"  # the name of the list in the template
    paginate_by = 12

    def get_queryset(self):
        """Visible products, narrowed by the category and then by the filters."""
        # select_related fetches brand and category in the same query, so the
        # page does not ask the database again for every product card.
        products = (
            Product.objects.active().with_rating().select_related("brand", "category")
        )
        # /products/ has no slug; /category/<slug>/ does.
        self.category = None
        slug = self.kwargs.get("slug")
        if slug:
            self.category = get_object_or_404(
                Category.objects.select_related("parent"), slug=slug
            )
            # Products placed in the category itself OR in one of its
            # sub-categories (the tree is two levels deep).
            products = products.filter(
                Q(category=self.category) | Q(category__parent=self.category)
            )
        return apply_filters(products, self.request.GET)

    def get_context_data(self, **kwargs):
        """Add the category and the choices offered by the filter form."""
        context = super().get_context_data(**kwargs)
        context["category"] = self.category
        # The category menu comes from the database, so a category an admin
        # adds shows up by itself. The table is small: one query fetches
        # every category and Python splits them into the two rows.
        categories = list(Category.objects.all())
        context["top_categories"] = [c for c in categories if c.parent_id is None]
        if self.category:
            # The open top category: the category itself, or the parent of
            # an open sub-category. Sub-categories share their parent's
            # scene and the row of sub-category chips.
            top = self.category.parent or self.category
            context["top_category"] = top
            context["sub_categories"] = [c for c in categories if c.parent_id == top.pk]
            context["scene"] = category_scene(top)
        context["brands"] = Brand.objects.all()
        # Every colour in use, once each, for the colour drop-down.
        context["colours"] = (
            Product.objects.active()
            .exclude(colour="")
            .values_list("colour", flat=True)
            .order_by("colour")
            .distinct()
        )
        context["layouts"] = Product.Layout.choices
        context["switch_types"] = Product.SwitchType.choices
        # Log the search once, on its first page: opening page 2 of the same
        # results is not a new search. paginator.count is the number of
        # products found over all pages.
        if "page" not in self.request.GET:
            record_search(
                self.request, self.request.GET.get("q", ""), context["paginator"].count
            )
        return context


class ProductDetailView(DetailView):
    """The page of one product, found by the slug in /products/<slug>/."""

    template_name = "catalog/product_detail.html"
    context_object_name = "product"

    def get_queryset(self):
        """Only visible products: an inactive one gives a 404 page.

        DetailView looks the slug up in this queryset and answers "not found"
        when nothing matches, so hiding a product here hides its page too.
        """
        return (
            Product.objects.active()
            .with_rating()
            # category__parent: the breadcrumb shows the parent category too.
            .select_related("brand", "category__parent")
        )

    def get_object(self, queryset=None):
        """Find the product and log this visit to its page.

        A slug that matches nothing raises the 404 inside super(), before
        the logging line, so only real product pages are counted.
        """
        product = super().get_object(queryset)
        record_view(self.request, product)
        return product

    def get_context_data(self, **kwargs):
        """Add what the logged-in user already did with this product.

        The page uses it to fill the rating form with the user's own rating
        and to label the wishlist button "Add" or "Remove".
        """
        context = super().get_context_data(**kwargs)
        user = self.request.user
        if user.is_authenticated:
            # first() gives the rating, or None if the user has not rated yet.
            context["user_rating"] = Rating.objects.filter(
                user=user, product=self.object
            ).first()
            context["in_wishlist"] = WishlistItem.objects.filter(
                user=user, product=self.object
            ).exists()
            # An empty, unsaved review in the user's name: the page renders
            # it into a <template> that engagement.js copies when the user
            # writes their first review, so their name comes from here and
            # the rating endpoint's answer needs nothing about people.
            context["blank_review"] = Rating(user=user)
        # The written reviews, newest first. A rating with no text has
        # nothing to read, so it only counts in the average.
        # select_related: the reviewer's name comes in the same query.
        # A known limit: capped at 50; a product with more would need real paging.
        reviews = list(
            self.object.ratings.exclude(review="")
            .select_related("user")
            .order_by("-created_at")[:50]
        )
        context["reviews"] = reviews[:REVIEWS_SHOWN]
        context["more_reviews"] = reviews[REVIEWS_SHOWN:]
        # "Builders also viewed": suggestions, without this product itself.
        context["recommended"] = recommend(user, exclude_product=self.object)
        return context
