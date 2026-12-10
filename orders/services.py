"""The rules of the cart and of checkout, kept apart from the web pages.

The views in orders/views.py only read the request and call these
functions. Having the rules in one place means they can be tested without
a browser and cannot be skipped by a page that forgets a check.
"""

import secrets
from decimal import Decimal

from django.db import transaction

from catalog.models import Product

from .models import Cart, CartItem, Order, OrderItem


class EmptyCartError(Exception):
    """Checkout was asked for, but the cart has no lines."""


class OrderLockedError(Exception):
    """The order has left the warehouse (or was cancelled): it can no longer change."""


class InsufficientStockError(Exception):
    """A product cannot be supplied in the wanted quantity.

    The product is kept on the error (error.product) so the page can say
    which one it was.
    """

    def __init__(self, product):
        """Remember the product that ran short."""
        self.product = product
        super().__init__(f"Not enough stock for {product}")


class PaymentDeclinedError(Exception):
    """The (simulated) bank refused the card. Nothing was charged."""


# The test card numbers the checkout page lists. There is no real payment
# gateway: every other valid number is accepted, this one is refused.
DECLINED_CARD = "4000000000000002"


def card_brand(number):
    """Name the card scheme from the first digits of its number."""
    if number.startswith("4"):
        return "Visa"
    if number[:2] in ("34", "37"):
        return "Amex"
    if 51 <= int(number[:2]) <= 55 or 2221 <= int(number[:4]) <= 2720:
        return "Mastercard"
    return "Card"


# The most digits a card of each brand has. Visa and Mastercard numbers are
# 16 long, Amex 15; any other card may be up to 19, the most any brand uses.
# static/js/checkout.js stops the typing at the same lengths.
CARD_MAX_DIGITS = {"Visa": 16, "Mastercard": 16, "Amex": 15, "Card": 19}


def simulate_payment(card_number, amount):
    """Pretend to charge `amount` to a card; return what the order keeps.

    No network call is made. The answer holds only the brand, the last
    four digits and a made-up transaction reference: the full number and
    the CVC are never returned, so they cannot be saved by mistake.
    Raises PaymentDeclinedError for the decline test card.
    """
    if card_number == DECLINED_CARD:
        raise PaymentDeclinedError(f"Card declined for {amount}")
    return {
        "card_brand": card_brand(card_number),
        "card_last4": card_number[-4:],
        "payment_reference": "SIM-" + secrets.token_hex(6).upper(),
    }


def add_to_cart(user, product, quantity=1):
    """Put `quantity` more of a product in the user's cart; return the line.

    Adding a product that is already there raises its quantity. Raises
    ValueError for a quantity below 1 and InsufficientStockError if the
    line would then hold more than the shop has.
    """
    if quantity < 1:
        raise ValueError("quantity must be at least 1")
    # The cart is created the first time something is added to it.
    cart, _ = Cart.objects.get_or_create(user=user)
    item = CartItem.objects.filter(cart=cart, product=product).first()
    wanted = quantity + (item.quantity if item else 0)
    if wanted > product.stock:
        raise InsufficientStockError(product)
    if item is None:
        return CartItem.objects.create(cart=cart, product=product, quantity=wanted)
    item.quantity = wanted
    item.save(update_fields=["quantity"])
    return item


def set_quantity(user, product, quantity):
    """Set a cart line to exactly `quantity`; 0 removes the line.

    Raises ValueError for a negative quantity and InsufficientStockError
    for more than the shop has.
    """
    if quantity < 0:
        raise ValueError("quantity cannot be negative")
    cart, _ = Cart.objects.get_or_create(user=user)
    if quantity == 0:
        CartItem.objects.filter(cart=cart, product=product).delete()
        return
    if quantity > product.stock:
        raise InsufficientStockError(product)
    CartItem.objects.update_or_create(
        cart=cart, product=product, defaults={"quantity": quantity}
    )


@transaction.atomic
def checkout(user, shipping, card_number=None):
    """Turn the user's cart into a pending order and return the order.

    `shipping` is a dict of Order fields: at least "shipping_name" and
    "shipping_address". With a card_number, the total is charged to it
    (simulate_payment) once it is known. Raises EmptyCartError if there
    is nothing to buy, InsufficientStockError(product) if a product ran
    short and PaymentDeclinedError if the card is refused. Any of them
    rolls everything back, so the cart is kept to try again.

    Two things make this safe:

    * transaction.atomic: every database write below is one unit. If an
      exception leaves this function, the database undoes all of them
      (a rollback). So there is never an order without its lines, and
      never stock taken for an order that was not created.

    * select_for_update(): the product rows are locked until the
      transaction ends. If two people check out the last keyboard at the
      same moment, the second request waits here until the first has
      finished, then reads the new stock (0) and is refused. Without the
      lock both could read "1 in stock" and both would buy it.
      SQLite ignores the lock (it lets only one writer in at a time
      anyway); PostgreSQL on the live site applies it.
    """
    items = list(CartItem.objects.filter(cart__user=user))
    if not items:
        raise EmptyCartError("The cart is empty")

    # Lock the products and read their current stock and price. in_bulk
    # gives a dict {product id: product}. Ordering by id means every
    # checkout locks rows in the same order, so two of them cannot each
    # hold a row the other is waiting for (a deadlock).
    products = (
        Product.objects.select_for_update()
        .order_by("pk")
        .in_bulk([item.product_id for item in items])
    )

    # The order needs a total before it can be saved; the real one is
    # stored once the lines are known.
    order = Order.objects.create(user=user, total=Decimal("0.00"), **shipping)

    total = Decimal("0.00")
    for item in sorted(items, key=lambda item: item.product_id):
        product = products[item.product_id]
        # Check again, now under the lock: the stock may have dropped (or
        # the product been hidden) since it was put in the cart. Raising
        # here rolls back the order and every earlier stock change.
        if not product.is_active or item.quantity > product.stock:
            raise InsufficientStockError(product)

        # Snapshots: the name and price are copied from the database (never
        # from the request), so later edits to the product leave the order
        # as it was.
        line = OrderItem.objects.create(
            order=order,
            product=product,
            name_snapshot=product.name,
            price_snapshot=product.price,
            quantity=item.quantity,
        )
        # Decimal x int stays an exact Decimal: no float rounding in money.
        total += line.price_snapshot * line.quantity

        product.stock -= item.quantity
        product.save(update_fields=["stock"])

    order.total = total
    fields = ["total"]
    if card_number is not None:
        # Charged last, when stock and total are settled. A decline raises
        # inside the transaction, so the order and stock changes are undone.
        payment = simulate_payment(card_number, total)
        for name, value in payment.items():
            setattr(order, name, value)
        fields += list(payment)
    order.save(update_fields=fields)

    # The cart has become an order, so its lines are no longer needed.
    CartItem.objects.filter(cart__user=user).delete()
    return order


def lock_pending(order):
    """Lock the order's row, read it again and check it is still pending.

    Called inside a transaction, so a staff member marking the order
    shipped at the same moment waits, and is not overwritten. Returns the
    fresh order; raises OrderLockedError if it is no longer pending.
    """
    fresh = Order.objects.select_for_update().get(pk=order.pk)
    if fresh.status != Order.Status.PENDING:
        raise OrderLockedError(f"Order #{order.pk} is {fresh.status}")
    return fresh


@transaction.atomic
def update_shipping(order, shipping):
    """Change where a pending order goes; return the saved order.

    `shipping` is ShippingForm.shipping(): the address parts and the
    joined address. Nothing else (lines, total, payment) can change.
    """
    order = lock_pending(order)
    for name, value in shipping.items():
        setattr(order, name, value)
    order.save(update_fields=list(shipping))
    return order


@transaction.atomic
def cancel_order(order):
    """Cancel a pending order and put its products back in stock.

    Lines whose product was deleted since have nothing to go back to and
    are skipped. Raises OrderLockedError if the order is no longer pending,
    so it can never be cancelled (and restocked) twice.
    """
    order = lock_pending(order)
    lines = list(order.items.exclude(product=None))
    # Locked in id order, like checkout(), so the two cannot deadlock.
    products = (
        Product.objects.select_for_update()
        .order_by("pk")
        .in_bulk([line.product_id for line in lines])
    )
    for line in lines:
        product = products[line.product_id]
        product.stock += line.quantity
        product.save(update_fields=["stock"])
    order.status = Order.Status.CANCELLED
    order.save(update_fields=["status"])
    return order
