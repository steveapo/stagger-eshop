"""Shopping carts and placed orders."""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.functional import cached_property

from catalog.models import Product

# Where the shop delivers: the countries of the European Union (ISO code,
# name), sorted by name. Prices are in euro, so the list stays in the EU.
COUNTRIES = [
    ("AT", "Austria"), ("BE", "Belgium"), ("BG", "Bulgaria"), ("HR", "Croatia"),
    ("CY", "Cyprus"), ("CZ", "Czechia"), ("DK", "Denmark"), ("EE", "Estonia"),
    ("FI", "Finland"), ("FR", "France"), ("DE", "Germany"), ("GR", "Greece"),
    ("HU", "Hungary"), ("IE", "Ireland"), ("IT", "Italy"), ("LV", "Latvia"),
    ("LT", "Lithuania"), ("LU", "Luxembourg"), ("MT", "Malta"),
    ("NL", "Netherlands"), ("PL", "Poland"), ("PT", "Portugal"),
    ("RO", "Romania"), ("SK", "Slovakia"), ("SI", "Slovenia"), ("ES", "Spain"),
    ("SE", "Sweden"),
]

# The international calling code of each country above, for the phone
# field of the checkout. A plain dict, not a model field: no migration.
DIAL_CODES = {
    "AT": "+43", "BE": "+32", "BG": "+359", "HR": "+385", "CY": "+357",
    "CZ": "+420", "DK": "+45", "EE": "+372", "FI": "+358", "FR": "+33",
    "DE": "+49", "GR": "+30", "HU": "+36", "IE": "+353", "IT": "+39",
    "LV": "+371", "LT": "+370", "LU": "+352", "MT": "+356", "NL": "+31",
    "PL": "+48", "PT": "+351", "RO": "+40", "SK": "+421", "SI": "+386",
    "ES": "+34", "SE": "+46",
}


def flag(code):
    """The flag emoji of a two-letter country code, e.g. "GR" gives 🇬🇷.

    A flag emoji is the two letters written with the "regional indicator"
    symbols, which start at U+1F1E6 for A. Windows has no flag pictures
    and shows the two letters instead, which still reads fine.
    """
    return "".join(chr(0x1F1E6 + ord(letter) - ord("A")) for letter in code.upper())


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
    # The whole address as lines of text, for the order pages. Orders from
    # before the checkout asked for the parts have only this.
    shipping_address = models.TextField()
    # The same address in parts, so the next checkout can be filled in.
    # Blank on older orders.
    shipping_line1 = models.CharField("address line 1", max_length=255, blank=True)
    shipping_line2 = models.CharField("address line 2", max_length=255, blank=True)
    shipping_city = models.CharField("city", max_length=100, blank=True)
    shipping_postcode = models.CharField("postal code", max_length=20, blank=True)
    shipping_country = models.CharField("country", max_length=2, choices=COUNTRIES, blank=True)
    shipping_phone = models.CharField("phone", max_length=30, blank=True)
    # What is kept of the (simulated) payment. Never the full card number
    # or the CVC: only the brand, the last four digits and a reference.
    card_brand = models.CharField(max_length=20, blank=True)
    card_last4 = models.CharField(max_length=4, blank=True)
    payment_reference = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]  # newest first
        # Every order list sorts by date, and the dashboard filters by it.
        indexes = [models.Index(fields=["created_at"], name="order_created_at")]

    def __str__(self):
        """Show the order number and its owner, if the account still exists."""
        return f"Order #{self.pk} by {self.user or 'deleted user'}"

    @cached_property
    def stage(self):
        """Where the order is now, worked out once per page (see tracking.stage)."""
        from .tracking import stage  # tracking imports this module

        return stage(self)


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
