"""The rules of the cart and of checkout, kept apart from the web pages.

The views in orders/views.py only read the request and call these
functions. Having the rules in one place means they can be tested without
a browser and cannot be skipped by a page that forgets a check.
"""

from decimal import Decimal

from django.db import transaction

from catalog.models import Product

from .models import Cart, CartItem, Order, OrderItem


class EmptyCartError(Exception):
    """Checkout was asked for, but the cart has no lines."""


class InsufficientStockError(Exception):
    """A product cannot be supplied in the wanted quantity.

    The product is kept on the error (error.product) so the page can say
    which one it was.
    """

    def __init__(self, product):
        """Remember the product that ran short."""
        self.product = product
        super().__init__(f"Not enough stock for {product}")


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
def checkout(user, shipping):
    """Turn the user's cart into a pending order and return the order.

    `shipping` is a dict with the keys "shipping_name" and
    "shipping_address". Raises EmptyCartError if there is nothing to buy
    and InsufficientStockError(product) if a product ran short.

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
    order = Order.objects.create(
        user=user,
        total=Decimal("0.00"),
        shipping_name=shipping["shipping_name"],
        shipping_address=shipping["shipping_address"],
    )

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
    order.save(update_fields=["total"])

    # The cart has become an order, so its lines are no longer needed.
    CartItem.objects.filter(cart__user=user).delete()
    return order
