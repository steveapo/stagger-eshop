"""The /manage/ pages: products, categories, brands, reviews and users.

Who may do what:
- privileged users and administrators list, add and edit the catalogue,
  and moderate reviews (list and delete them);
- only administrators delete catalogue entries, and only they see the
  user pages.

The role mixin always comes first in a view's parent list, so its check
runs before any other code of the view.
"""

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, ProtectedError
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    TemplateView,
    UpdateView,
)

from accounts.mixins import AdministratorRequiredMixin, StaffRequiredMixin
from accounts.models import User
from backoffice.forms import (
    BrandForm,
    CategoryForm,
    ProductForm,
    ProductImageFormSet,
    ReviewFilterForm,
    UserCreateForm,
    UserEditForm,
    is_last_administrator,
)
from catalog.models import Brand, Category, Product
from engagement.models import Rating

# Rows per page on every list.
PAGE_SIZE = 20


class ManageHomeView(StaffRequiredMixin, TemplateView):
    """Start page with links to the lists."""

    template_name = "backoffice/home.html"


class SavedMessageMixin:
    """After a valid form is saved, tell the user so on the next page."""

    def form_valid(self, form):
        """Save through the parent view, then queue the message."""
        response = super().form_valid(form)
        messages.success(self.request, f"{self.object} was saved.")
        return response


class ConfirmDeleteMixin:
    """Shared by every delete page.

    DeleteView shows the confirmation page on GET and deletes on POST only,
    so a link or an image tag (which can only send GET) can never delete.
    """

    template_name = "backoffice/confirm_delete.html"

    def form_valid(self, form):
        """Delete the object, or explain why it has to stay."""
        name = str(self.object)
        try:
            self.object.delete()
        except ProtectedError:
            # Product.brand and Product.category use on_delete=PROTECT: the
            # database layer refuses the delete while products still point
            # here. Without this the page would crash with a 500.
            messages.error(
                self.request,
                f"{name} cannot be deleted while products still use it. "
                "Move or delete those products first.",
            )
        else:
            messages.success(self.request, f"{name} was deleted.")
        return redirect(self.success_url)


# --- Products ---------------------------------------------------------------


class ProductListView(StaffRequiredMixin, ListView):
    """All products, active or not."""

    # select_related joins brand and category into the same query, so the
    # table does not run two more queries for every row.
    queryset = Product.objects.select_related("brand", "category")
    paginate_by = PAGE_SIZE
    template_name = "backoffice/product_list.html"
    context_object_name = "products"


class ProductEditMixin:
    """Product form plus its gallery rows, shared by the add and edit pages."""

    model = Product
    form_class = ProductForm
    template_name = "backoffice/product_form.html"
    success_url = reverse_lazy("manage_product_list")

    def get_context_data(self, **kwargs):
        """Add the gallery rows to the page, unless form_valid already did."""
        context = super().get_context_data(**kwargs)
        if "image_formset" not in context:
            # "or None": on a GET there is no posted data, and an empty
            # dictionary would make the formset think it was submitted.
            context["image_formset"] = ProductImageFormSet(
                self.request.POST or None,
                self.request.FILES or None,
                instance=self.object,
            )
        return context

    def form_valid(self, form):
        """The product fields are fine; save only if the gallery rows are too."""
        formset = ProductImageFormSet(
            self.request.POST, self.request.FILES, instance=form.instance
        )
        if not formset.is_valid():
            return self.render_to_response(
                self.get_context_data(form=form, image_formset=formset)
            )
        # One transaction: the product and its pictures are saved together
        # or not at all.
        with transaction.atomic():
            self.object = form.save()
            formset.save()
        messages.success(self.request, f"{self.object} was saved.")
        return redirect(self.success_url)


class ProductCreateView(StaffRequiredMixin, ProductEditMixin, CreateView):
    """Add a product."""


class ProductUpdateView(StaffRequiredMixin, ProductEditMixin, UpdateView):
    """Edit a product."""


class ProductDeleteView(AdministratorRequiredMixin, ConfirmDeleteMixin, DeleteView):
    """Delete a product. Order lines that held it stay (see OrderItem)."""

    model = Product
    success_url = reverse_lazy("manage_product_list")
    extra_context = {"cancel_url": success_url}


# --- Categories -------------------------------------------------------------


class CategoryListView(StaffRequiredMixin, ListView):
    """All categories with their parent and number of products."""

    # The count is worked out by the database inside the same query.
    # A query with a count loses the model's default order, so name it again.
    queryset = (
        Category.objects.select_related("parent")
        .annotate(product_count=Count("products"))
        .order_by("name")
    )
    paginate_by = PAGE_SIZE
    template_name = "backoffice/category_list.html"
    context_object_name = "categories"


class CategoryEditMixin:
    """Settings shared by the add and edit pages of a category."""

    model = Category
    form_class = CategoryForm
    template_name = "backoffice/form.html"
    success_url = reverse_lazy("manage_category_list")
    extra_context = {"kind": "category", "cancel_url": success_url}


class CategoryCreateView(
    StaffRequiredMixin, CategoryEditMixin, SavedMessageMixin, CreateView
):
    """Add a category."""


class CategoryUpdateView(
    StaffRequiredMixin, CategoryEditMixin, SavedMessageMixin, UpdateView
):
    """Edit a category."""


class CategoryDeleteView(AdministratorRequiredMixin, ConfirmDeleteMixin, DeleteView):
    """Delete a category and its sub-categories, if none holds products."""

    model = Category
    success_url = reverse_lazy("manage_category_list")
    extra_context = {"cancel_url": success_url}


# --- Brands -----------------------------------------------------------------


class BrandListView(StaffRequiredMixin, ListView):
    """All brands with their number of products."""

    queryset = Brand.objects.annotate(product_count=Count("products")).order_by("name")
    paginate_by = PAGE_SIZE
    template_name = "backoffice/brand_list.html"
    context_object_name = "brands"


class BrandEditMixin:
    """Settings shared by the add and edit pages of a brand."""

    model = Brand
    form_class = BrandForm
    template_name = "backoffice/form.html"
    success_url = reverse_lazy("manage_brand_list")
    extra_context = {"kind": "brand", "cancel_url": success_url}


class BrandCreateView(StaffRequiredMixin, BrandEditMixin, SavedMessageMixin, CreateView):
    """Add a brand."""


class BrandUpdateView(StaffRequiredMixin, BrandEditMixin, SavedMessageMixin, UpdateView):
    """Edit a brand."""


class BrandDeleteView(AdministratorRequiredMixin, ConfirmDeleteMixin, DeleteView):
    """Delete a brand that no product uses."""

    model = Brand
    success_url = reverse_lazy("manage_brand_list")
    extra_context = {"cancel_url": success_url}


# --- Users (administrators only) --------------------------------------------

# The user pages call the account "account" in their templates. The default
# name would be "user", which already means "whoever is logged in" there.


class UserListView(AdministratorRequiredMixin, ListView):
    """All accounts."""

    # Ordered, because pages of an unordered list can repeat or skip rows.
    queryset = User.objects.order_by("username")
    paginate_by = PAGE_SIZE
    template_name = "backoffice/user_list.html"
    context_object_name = "accounts"


class UserCreateView(AdministratorRequiredMixin, SavedMessageMixin, CreateView):
    """Open an account for someone, with a password and a role."""

    model = User
    form_class = UserCreateForm
    template_name = "backoffice/form.html"
    success_url = reverse_lazy("manage_user_list")
    extra_context = {"kind": "user", "cancel_url": success_url}


class UserUpdateView(AdministratorRequiredMixin, SavedMessageMixin, UpdateView):
    """Change the email, name, role and active flag of an account."""

    model = User
    form_class = UserEditForm
    template_name = "backoffice/form.html"
    context_object_name = "account"
    success_url = reverse_lazy("manage_user_list")
    extra_context = {"kind": "user", "cancel_url": success_url}

    def get_form_kwargs(self):
        """Tell the form who is logged in, for its lock-out checks."""
        kwargs = super().get_form_kwargs()
        kwargs["acting_user"] = self.request.user
        return kwargs


class UserDeleteView(AdministratorRequiredMixin, ConfirmDeleteMixin, DeleteView):
    """Delete an account. Its orders stay, without an owner (see Order.user)."""

    model = User
    context_object_name = "account"
    success_url = reverse_lazy("manage_user_list")
    extra_context = {"cancel_url": success_url}

    def form_valid(self, form):
        """Refuse the deletes that could leave the shop without an administrator."""
        if self.object == self.request.user:
            messages.error(self.request, "You cannot delete your own account.")
            return redirect(self.success_url)
        if self.object.is_administrator and is_last_administrator(self.object):
            messages.error(self.request, "The last administrator cannot be deleted.")
            return redirect(self.success_url)
        return super().form_valid(form)


# --- Reviews (moderation) ---------------------------------------------------


class ReviewListView(StaffRequiredMixin, ListView):
    """Every rating, newest first, filtered by product and by "has text"."""

    paginate_by = PAGE_SIZE
    template_name = "backoffice/review_list.html"
    context_object_name = "reviews"

    def get_queryset(self):
        """Apply the filters from the address (?product=3&has_text=yes)."""
        reviews = Rating.objects.select_related("user", "product").order_by(
            "-created_at", "-pk"
        )
        # A filter form with a bad value (say a deleted product) is ignored
        # rather than shown as an error: the list then shows everything.
        self.filter_form = ReviewFilterForm(self.request.GET or None)
        if self.filter_form.is_valid():
            product = self.filter_form.cleaned_data["product"]
            has_text = self.filter_form.cleaned_data["has_text"]
            if product:
                reviews = reviews.filter(product=product)
            if has_text == "yes":
                reviews = reviews.exclude(review="")
            elif has_text == "no":
                reviews = reviews.filter(review="")
        return reviews

    def get_context_data(self, **kwargs):
        """Hand the filter form to the page."""
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        return context


class ReviewDeleteView(StaffRequiredMixin, ConfirmDeleteMixin, DeleteView):
    """Remove a rating and its review.

    Nothing else needs updating: a product's average is worked out from
    its ratings each time it is shown (Product.objects.with_rating()).
    """

    model = Rating
    success_url = reverse_lazy("manage_review_list")
    extra_context = {"cancel_url": success_url}
