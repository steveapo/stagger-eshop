"""Pages of the catalogue: the product lists and the product page."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.views.generic import DetailView, ListView, TemplateView

from .filters import apply_filters
from .models import Brand, Category, Product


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
