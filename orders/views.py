"""Views of the orders app: cart, checkout and order history.

Every view needs a login. The views stay thin: they read the request, call
a function in orders/services.py and turn its errors into a message for
the person, so a full cart or an empty one is never a server error.
"""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, FormView, ListView, TemplateView

from catalog.models import Product
from recommender.services import recommend

from .forms import QuantityForm, ShippingForm
from .models import CartItem, Order
from .services import (
    EmptyCartError,
    InsufficientStockError,
    add_to_cart,
    checkout,
    set_quantity,
)


def cart_summary(user):
    """Return the user's cart lines and their total for a template.

    Each line gets a line_total attribute (price x quantity). Prices are
    read from the products in the database, never from the request.
    """
    # select_related fetches the products in the same query as the lines.
    items = list(
        CartItem.objects.filter(cart__user=user)
        .select_related("product")
        .order_by("product__name")
    )
    for item in items:
        item.line_total = item.product.price * item.quantity
    return {"items": items, "total": sum(item.line_total for item in items)}


def stock_message(product):
    """Explain an InsufficientStockError in words the customer can act on."""
    if not product.is_active or product.stock == 0:
        return f"{product.name} is no longer in stock."
    return f"Only {product.stock} of {product.name} in stock."


class CartView(LoginRequiredMixin, TemplateView):
    """Show what is in the logged-in person's cart."""

    template_name = "orders/cart.html"

    def get_context_data(self, **kwargs):
        """Add the cart lines, the total and a few suggestions to the page."""
        context = super().get_context_data(**kwargs)
        context.update(cart_summary(self.request.user))
        context["recommended"] = recommend(self.request.user)
        return context


class CartChangeView(LoginRequiredMixin, View):
    """Shared steps of the two cart-changing views below.

    Only POST is accepted: a GET must never change data, otherwise a plain
    link (or an image tag on another site) could fill somebody's cart.
    Django answers any other method with 405.
    """

    http_method_names = ["post"]

    def post(self, request, slug):
        """Read the quantity, change the cart, go back to the cart page."""
        product = self.get_product(slug)
        form = QuantityForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Please enter a whole number for the quantity.")
            return redirect("cart")
        try:
            self.change_cart(product, form.cleaned_data["quantity"])
        except ValueError:
            messages.error(request, "The quantity must be at least 1.")
        except InsufficientStockError as error:
            messages.error(request, stock_message(error.product))
        else:
            messages.success(request, "Your cart was updated.")
        return redirect("cart")


class CartAddView(CartChangeView):
    """POST /cart/add/<slug>/: add a product to the cart."""

    def get_product(self, slug):
        """Only products customers may see can be added; others give 404."""
        return get_object_or_404(Product.objects.active(), slug=slug)

    def change_cart(self, product, quantity):
        """Add the quantity on top of what is already in the cart."""
        add_to_cart(self.request.user, product, quantity)


class CartUpdateView(CartChangeView):
    """POST /cart/update/<slug>/: set a line's quantity; 0 removes it."""

    def get_product(self, slug):
        """Any product: a line whose product was hidden must stay removable."""
        return get_object_or_404(Product, slug=slug)

    def change_cart(self, product, quantity):
        """Replace the line's quantity."""
        set_quantity(self.request.user, product, quantity)


class CheckoutView(LoginRequiredMixin, FormView):
    """Ask where to send the order, then place it. There is no payment step."""

    form_class = ShippingForm
    template_name = "orders/checkout.html"

    def get(self, request, *args, **kwargs):
        """With nothing in the cart there is nothing to check out."""
        if not CartItem.objects.filter(cart__user=request.user).exists():
            messages.error(request, "Your cart is empty.")
            return redirect("cart")
        return super().get(request, *args, **kwargs)

    def get_initial(self):
        """Prefill the form from the profile; the person can still edit it."""
        user = self.request.user
        # filter(None, ...) drops the parts of the address that are empty.
        address = ", ".join(filter(None, [user.address_line, user.postcode, user.city]))
        return {
            "shipping_name": user.get_full_name() or user.username,
            "shipping_address": address,
        }

    def get_context_data(self, **kwargs):
        """Show the cart next to the form so the person sees what they buy."""
        context = super().get_context_data(**kwargs)
        context.update(cart_summary(self.request.user))
        return context

    def form_valid(self, form):
        """Place the order; on a known problem go back to the cart and say why."""
        try:
            order = checkout(self.request.user, form.cleaned_data)
        except EmptyCartError:
            messages.error(self.request, "Your cart is empty.")
            return redirect("cart")
        except InsufficientStockError as error:
            messages.error(self.request, stock_message(error.product))
            return redirect("cart")
        messages.success(self.request, "Thank you, your order was placed.")
        return redirect("order_detail", pk=order.pk)


class OrderListView(LoginRequiredMixin, ListView):
    """The logged-in person's orders, newest first (the model's ordering)."""

    template_name = "orders/order_list.html"
    context_object_name = "orders"

    def get_queryset(self):
        """Only this person's orders."""
        return Order.objects.filter(user=self.request.user)


class OrderDetailView(LoginRequiredMixin, DetailView):
    """One order with its lines."""

    template_name = "orders/order_detail.html"
    context_object_name = "order"

    def get_queryset(self):
        """Look the order up among this person's orders only.

        DetailView searches this queryset for the pk in the URL. Somebody
        else's order is not in it, so the answer is 404, the same as for a
        number that does not exist. That way the page does not even reveal
        which order numbers are taken.
        """
        # prefetch_related loads all the lines in one extra query.
        return Order.objects.filter(user=self.request.user).prefetch_related("items")
