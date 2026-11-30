"""The catalogue: categories, brands, products and their pictures."""

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Avg, Count


class Category(models.Model):
    """A group of products. A category without a parent is a top-level one."""

    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    # "self" points at this same table. Deleting a parent deletes its
    # sub-categories too (unless they still hold products, see Product).
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="children",
    )

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        """Show the category by its name."""
        return self.name


class Brand(models.Model):
    """The maker of a product."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        """Show the brand by its name."""
        return self.name


class ProductQuerySet(models.QuerySet):
    """Extra, chainable filters for products: Product.objects.active()..."""

    def active(self):
        """Only the products customers may see."""
        return self.filter(is_active=True)

    def with_rating(self):
        """Add avg_rating and rating_count to every product.

        "ratings" is the related name of engagement.Rating.product. A product
        without ratings gets avg_rating None and rating_count 0.
        Stars are a Decimal; FloatField makes the average a plain float, the
        same on SQLite and PostgreSQL (SQLite would round a Decimal average
        to the column's one decimal place, PostgreSQL would not).
        """
        return self.annotate(
            avg_rating=Avg("ratings__stars", output_field=models.FloatField()),
            rating_count=Count("ratings"),
        )


class Product(models.Model):
    """Something the shop sells."""

    class Layout(models.TextChoices):
        """Keyboard sizes, from the smallest to the full board."""

        SIXTY = "60", "60%"
        SIXTY_FIVE = "65", "65%"
        SEVENTY_FIVE = "75", "75%"
        TKL = "tkl", "Tenkeyless"
        FULL = "full", "Full size"

    class SwitchType(models.TextChoices):
        """How a switch feels when pressed."""

        LINEAR = "linear", "Linear"
        TACTILE = "tactile", "Tactile"
        CLICKY = "clicky", "Clicky"

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    description = models.TextField(blank=True)
    # Decimal, never float: money must not pick up rounding errors.
    price = models.DecimalField(
        max_digits=8, decimal_places=2, validators=[MinValueValidator(0)]
    )
    stock = models.PositiveIntegerField(default=0)
    # PROTECT: a brand or category that still has products cannot be deleted.
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="products")
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products"
    )
    # Traits used by the filters. Blank when one does not apply
    # (a set of keycaps has no switch type).
    colour = models.CharField(max_length=50, blank=True)
    layout = models.CharField(max_length=10, choices=Layout.choices, blank=True)
    switch_type = models.CharField(
        max_length=10, choices=SwitchType.choices, blank=True
    )
    # Inactive products stay in the database but are hidden from customers.
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # max_length=255: on the live site the stored value is a full Blob URL.
    iso_image = models.ImageField(upload_to="products/iso/", max_length=255, blank=True)

    # Makes the ProductQuerySet methods available on Product.objects.
    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        # Speeds up the most common listing: one category, filtered or
        # sorted by price.
        indexes = [models.Index(fields=["category", "price"])]

    def __str__(self):
        """Show the product by its name."""
        return self.name


class ProductImage(models.Model):
    """One photo in a product's gallery."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="products/gallery/", max_length=255, blank=True)
    # Read out by screen readers, so it is required: forms and full_clean()
    # reject an image without one.
    alt_text = models.CharField(max_length=200)
    # Position in the gallery, smallest first.
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        """Show which product the image belongs to and its position."""
        return f"{self.product} image {self.order}"


class ProductLayer(models.Model):
    """One part of the exploded isometric view (case, plate, keycaps...)."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="layers")
    image = models.ImageField(upload_to="products/layers/", max_length=255, blank=True)
    label = models.CharField(max_length=50)
    # Stacking position: 0 is the bottom layer.
    z_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["z_order"]

    def __str__(self):
        """Show which product the layer belongs to and its name."""
        return f"{self.product} layer {self.label}"
