"""Pages of the catalogue: the product lists."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.views.generic import ListView

from .filters import apply_filters
from .models import Brand, Category, Product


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
