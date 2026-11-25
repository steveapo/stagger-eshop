"""What users do around products: rate, wishlist, view and search."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from catalog.models import Product


class Rating(models.Model):
    """One user's stars (and optional review) for one product."""

    # settings.AUTH_USER_MODEL is the string "accounts.User"; using it keeps
    # this app from importing the accounts app directly.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ratings"
    )
    # related_name="ratings" is what Product.objects.with_rating() relies on.
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="ratings")
    # Two guards for the 1 to 5 range. Validators run in forms and
    # full_clean() and give a friendly message; they do not run on a plain
    # save(), so the check constraint in Meta makes the database refuse too.
    stars = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    review = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        # Both rules are enforced by the database itself.
        constraints = [
            # One rating per user per product.
            models.UniqueConstraint(
                fields=["user", "product"], name="one_rating_per_user_per_product"
            ),
            # Q objects describe a condition; "&" means both must hold.
            models.CheckConstraint(
                condition=Q(stars__gte=1) & Q(stars__lte=5),
                name="rating_stars_between_1_and_5",
            ),
        ]

    def __str__(self):
        """Show who gave how many stars to what."""
        return f"{self.user} rated {self.product} {self.stars}/5"


class WishlistItem(models.Model):
    """A product a user saved for later."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wishlist_items"
    )
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="wishlist_items"
    )

    class Meta:
        # A product can be on the same wishlist only once.
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"], name="one_wishlist_item_per_user_per_product"
            )
        ]

    def __str__(self):
        """Show who wants what."""
        return f"{self.user} wants {self.product}"


class ProductView(models.Model):
    """One visit to a product page; feeds analytics and recommendations."""

    # Null for visitors who are not logged in. SET_NULL keeps the row for the
    # statistics when the account is deleted.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="product_views",
    )
    # Tells anonymous visitors apart. Django session keys are 32 characters.
    session_key = models.CharField(max_length=40, blank=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="views")
    viewed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        """Show which product was viewed and when."""
        return f"{self.product} viewed at {self.viewed_at}"


class SearchLog(models.Model):
    """One search somebody ran, and how many products it found."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="search_logs",
    )
    term = models.CharField(max_length=200)
    result_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        """Show the term and its number of results."""
        return f'"{self.term}" ({self.result_count} results)'
