"""Shopping carts and placed orders."""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from catalog.models import Product


class Cart(models.Model):
    """A user's basket. One-to-one: each user has at most one (user.cart)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cart"
    )

    def __str__(self):
        """Show whose cart this is."""
        return f"Cart of {self.user}"


class CartItem(models.Model):
    """One line in a cart: a product and how many of it."""

    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="cart_items")
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    class Meta:
        # One line per product; adding it again raises the quantity instead.
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "product"], name="one_cart_item_per_product"
            )
        ]

    def __str__(self):
        """Show the quantity and the product."""
        return f"{self.quantity} x {self.product}"


class Order(models.Model):
    """A completed checkout."""

    class Status(models.TextChoices):
        """Where the order is on its way to the customer."""

        PENDING = "pending", "Pending"
        SHIPPED = "shipped", "Shipped"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    # SET_NULL: deleting an account keeps its orders (with an empty user),
    # so the sales statistics stay complete.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    # Stored, not recalculated, so later price changes cannot alter it.
    total = models.DecimalField(max_digits=10, decimal_places=2)
    shipping_name = models.CharField(max_length=200)
    shipping_address = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]  # newest first

    def __str__(self):
        """Show the order number and its owner, if the account still exists."""
        return f"Order #{self.pk} by {self.user or 'deleted user'}"


class OrderItem(models.Model):
    """One line of an order, with a copy of the name and price at that moment."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    # SET_NULL: deleting the product later keeps this line. The snapshots
    # below still say what was bought and for how much.
    product = models.ForeignKey(
        Product, null=True, blank=True, on_delete=models.SET_NULL, related_name="order_items"
    )
    name_snapshot = models.CharField(max_length=200)
    price_snapshot = models.DecimalField(max_digits=8, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    def __str__(self):
        """Show the quantity and the saved product name."""
        return f"{self.quantity} x {self.name_snapshot}"
