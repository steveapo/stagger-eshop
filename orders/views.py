"""Views of the orders app: cart, checkout and order history.

Every view needs a login. The views stay thin: they read the request, call
a function in orders/services.py and turn its errors into a message for
the person, so a full cart or an empty one is never a server error.
"""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import DetailView, FormView, ListView, TemplateView, UpdateView

from accounts.mixins import ShopperRequiredMixin
from catalog.models import Product
from recommender.services import recommend

from .forms import CheckoutForm, QuantityForm, ShippingForm
from .models import CartItem, Order
from .services import (
    EmptyCartError,
    InsufficientStockError,
    OrderLockedError,
    PaymentDeclinedError,
    add_to_cart,
    cancel_order,
    checkout,
    set_quantity,
    update_shipping,
)
from .tracking import delivery_path


# Session key: the number of the order just paid, until its confirmation
# page has been shown once.
JUST_PAID = "just_paid"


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


class CartView(ShopperRequiredMixin, TemplateView):
    """Show what is in the logged-in person's cart."""

    template_name = "orders/cart.html"

    def get_context_data(self, **kwargs):
        """Add the cart lines, the total and a few suggestions to the page."""
        context = super().get_context_data(**kwargs)
        context.update(cart_summary(self.request.user))
        context["recommended"] = recommend(self.request.user)
        return context


class CartChangeView(ShopperRequiredMixin, View):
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


# never_cache: the page may hold typed card details after an error, so the
# browser is told not to keep a copy of it.
# sensitive_post_parameters: if the checkout ever fails with a server error,
# Django's error report (email or debug page) shows the card number and the
# CVC as stars instead of the digits.
@method_decorator(never_cache, name="dispatch")
@method_decorator(sensitive_post_parameters("card_number", "card_cvc"), name="dispatch")
class CheckoutView(ShopperRequiredMixin, FormView):
    """Ask for the address and a card, take a simulated payment, place the order."""

    form_class = CheckoutForm
    template_name = "orders/checkout.html"

    def get(self, request, *args, **kwargs):
        """With nothing in the cart there is nothing to check out."""
        if not CartItem.objects.filter(cart__user=request.user).exists():
            messages.error(request, "Your cart is empty.")
            return redirect("cart")
        return super().get(request, *args, **kwargs)

    def get_initial(self):
        """Prefill the address from the last order, else from the profile.

        Never the card: it is typed in each time.
        """
        user = self.request.user
        last = Order.objects.filter(user=user).exclude(shipping_line1="").first()
        if last:
            return {name: getattr(last, name) for name in CheckoutForm.Meta.fields}
        return {
            "shipping_name": user.get_full_name() or user.username,
            "shipping_line1": user.address_line,
            "shipping_city": user.city,
            "shipping_postcode": user.postcode,
            "shipping_phone": user.phone,
        }

    def get_context_data(self, **kwargs):
        """Show the cart next to the form so the person sees what they buy."""
        context = super().get_context_data(**kwargs)
        context.update(cart_summary(self.request.user))
        return context

    def form_valid(self, form):
        """Place the order; on a known problem go back to the cart and say why."""
        try:
            order = checkout(self.request.user, form.shipping(), form.cleaned_data["card_number"])
        except PaymentDeclinedError:
            form.add_error(
                "card_number",
                "This card was declined and nothing was charged. Try another card.",
            )
            return self.form_invalid(form)
        except EmptyCartError:
            messages.error(self.request, "Your cart is empty.")
            return redirect("cart")
        except InsufficientStockError as error:
            messages.error(self.request, stock_message(error.product))
            return redirect("cart")
        # The confirmation page celebrates this order once (see below).
        self.request.session[JUST_PAID] = order.pk
        # Redirect after the POST, so reloading the next page cannot pay twice.
        return redirect("order_confirmation", pk=order.pk)


class OrderListView(ShopperRequiredMixin, ListView):
    """The logged-in person's orders, newest first (the model's ordering)."""

    template_name = "orders/order_list.html"
    context_object_name = "orders"

    def get_queryset(self):
        """Only this person's orders."""
        return Order.objects.filter(user=self.request.user)


class OrderDetailView(ShopperRequiredMixin, DetailView):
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
        return Order.objects.filter(user=self.request.user).prefetch_related("items__product")

    def get_context_data(self, **kwargs):
        """Add the demo delivery path: the steps of the order so far."""
        context = super().get_context_data(**kwargs)
        context["delivery"] = delivery_path(self.object)
        return context


class OrderConfirmationView(OrderDetailView):
    """The page after paying: the payment, the address and what was bought.

    The same lookup as OrderDetailView, so only the owner can open it.
    """

    template_name = "orders/order_confirmation.html"

    def get_context_data(self, **kwargs):
        """Celebrate only the first view right after paying.

        The checkout leaves the order's number in the session; this page
        takes it out again, so a reload, or a visit later from the order
        list, shows the same page without the animation and the sound.
        """
        context = super().get_context_data(**kwargs)
        context["celebrate"] = self.request.session.pop(JUST_PAID, None) == self.object.pk
        return context


LOCKED_MESSAGE = "Order #{} has already left the warehouse, so it can no longer be changed."


class PendingOrderMixin:
    """Only the owner's pending orders; anything else goes back to the order page.

    Comes after ShopperRequiredMixin, so a customer is logged in here. The
    lookup is the owner's orders only: somebody else's order is a 404, as
    on the order page. The services check the status again under a lock,
    so a shipment at the same moment still wins (OrderLockedError).
    """

    context_object_name = "order"

    def get_queryset(self):
        """Look the order up among this person's orders only."""
        return Order.objects.filter(user=self.request.user)

    def dispatch(self, request, *args, **kwargs):
        """Send a shipped, delivered or cancelled order back to its page."""
        self.object = self.get_object()
        if self.object.status != Order.Status.PENDING:
            return self.locked()
        return super().dispatch(request, *args, **kwargs)

    def locked(self):
        """Say why nothing changed and show the order."""
        messages.error(self.request, LOCKED_MESSAGE.format(self.object.pk))
        return redirect("order_detail", pk=self.object.pk)


class OrderEditView(ShopperRequiredMixin, PendingOrderMixin, UpdateView):
    """GET/POST /orders/<pk>/edit/: change where a pending order goes.

    Only the address: the products and the payment are settled at checkout.
    """

    form_class = ShippingForm
    template_name = "orders/order_edit.html"

    def form_valid(self, form):
        """Save through the service (not form.save()), so the rules apply."""
        try:
            update_shipping(self.object, form.shipping())
        except OrderLockedError:
            return self.locked()
        messages.success(self.request, "The shipping address was updated.")
        return redirect("order_detail", pk=self.object.pk)


class OrderCancelView(ShopperRequiredMixin, PendingOrderMixin, DetailView):
    """GET /orders/<pk>/cancel/ asks; POST cancels the order.

    The GET changes nothing, so a link can never cancel an order; only the
    button of the page (a POST with the CSRF token) does.
    """

    template_name = "orders/order_cancel.html"

    def post(self, request, *args, **kwargs):
        """Cancel, give the stock back, say where the money goes."""
        try:
            order = cancel_order(self.object)
        except OrderLockedError:
            return self.locked()
        text = f"Order #{order.pk} was cancelled."
        if order.card_last4:
            text += (f" The €{order.total} is refunded to your "
                     f"{order.card_brand} ending in {order.card_last4}.")
        messages.success(request, text)
        return redirect("order_detail", pk=order.pk)
