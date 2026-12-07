"""Fills the database with a small demo shop.

Run it with:  python manage.py seed_demo

It creates the catalogue (categories, brands, products and their
pictures), the demo accounts, and a month of made-up activity: orders,
ratings, searches, product views and wishlists, so the dashboards and the
order pages have something to show.

It is safe to run again: every row is looked up first and only created
when missing, so a second run changes nothing. Pictures are only added to
a product that has none, and a password is only set when an account is
first created, so later changes are kept.

The pictures come from catalog/demo_images/ (drawn by make_images.cjs in
that folder). They are saved through the default storage: the media/
folder on a laptop, Vercel Blob on the live site.

After the pictures are drawn again, put the new ones on the site with:

    python manage.py seed_demo --refresh-images

That replaces the main picture and the gallery of the demo products
only, and only while they still hold the pictures this command put there:
a picture an admin uploaded is kept. The old files are deleted once the
new ones are saved, unless another row still uses them.
"""

import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import F
from django.http import QueryDict
from django.utils import timezone
from django.utils.text import slugify

from catalog.filters import apply_filters
from catalog.models import Brand, Category, Product, ProductImage
from engagement.models import ProductView, Rating, SearchLog, WishlistItem
from orders.models import COUNTRIES, CartItem, Order
from orders.services import add_to_cart, checkout

# The folder of the demo pictures: catalog/demo_images/.
IMAGES = Path(__file__).resolve().parents[2] / "demo_images"

# The one password shared by the demo accounts. Demo data only:
# change it (or delete the accounts) on a site that real people use.
DEMO_PASSWORD = "stagger-demo-2026"

# username -> (role stored on the user, days ago the account was made).
# The different sign-up days give the sign-ups chart a shape.
DEMO_USERS = {
    "admin_demo": ("admin", 60),
    "staff_demo": ("privileged", 58),
    "user_demo": ("user", 29),
    "customer2": ("user", 25),
    "customer3": ("user", 19),
    "customer4": ("user", 12),
    "customer5": ("user", 6),
}

# Top-level category -> its sub-categories.
CATEGORIES = {
    "Keyboards": ["Field 60", "Field Work"],
    "Keycaps": ["Single Keycaps", "Keycap Sets"],
    "Accessories": ["Comfort", "Spares and Tools", "Carry"],
}

# The shop's own brand and three made-up makers whose parts it also sells.
BRANDS = ["Stagger", "Varnel", "Loomwick", "Ferrow"]

# One row per product:
# (name, sub-category, price, stock, brand, colour, layout, switch type,
#  description). Only keyboards have a layout, and only keyboards and
# switches a switch type; the pages use that to tell the kinds apart.
PRODUCTS = [
    ("Field 60", "Field 60", "169.00", 14, "Stagger", "white", "60", "linear",
     "The magnetic gaming keyboard. You choose how deep a key goes before it fires, from 0.1 to 4.0 mm."),
    ("Field Work", "Field Work", "219.00", 8, "Stagger", "grey", "65", "tactile",
     "A split keyboard for people who write code all day. Two halves, set as far apart as your shoulders."),
    ("Grip keycap", "Single Keycaps", "4.90", 80, "Stagger", "blue", "", "",
     "Raised dots that keep your fingertip planted on WASD."),
    ("Bar keycap", "Single Keycaps", "4.90", 60, "Stagger", "white", "", "",
     "A ridge near the front edge. Find W again without looking down."),
    ("Step keycap", "Single Keycaps", "5.90", 45, "Stagger", "black", "", "",
     "A Caps Lock cut low next to A. Slip onto it and nothing happens."),
    ("Arc keycap", "Single Keycaps", "6.90", 40, "Stagger", "blue", "", "",
     "A rounded top for the space keys, right where your thumb lands sideways."),
    ("Reach keycap", "Single Keycaps", "5.90", 50, "Stagger", "grey", "", "",
     "A taller Shift or Ctrl, so your pinky stops stretching."),
    ("Shell keycap", "Single Keycaps", "6.90", 35, "Varnel", "clear", "", "",
     "A clear shell over a blue core. The letter is inside, so it can't rub off."),
    ("Front keycap", "Single Keycaps", "5.90", 55, "Varnel", "black", "", "",
     "Blank on top, letter on the front wall. Clean look, zero wear."),
    ("Grip set, WASD (4 caps)", "Keycap Sets", "16.90", 30, "Stagger", "blue", "", "",
     "Four Grip caps for W, A, S and D."),
    ("Movement set (7 caps)", "Keycap Sets", "29.00", 18, "Stagger", "white", "", "",
     "Grip on WASD, plus one Bar, one Step and one Arc."),
    ("Shell set, full board (61 caps)", "Keycap Sets", "59.00", 0, "Varnel", "clear", "", "",
     "A Shell cap for every key of Field 60."),
    ("Front set, full board (61 caps)", "Keycap Sets", "54.00", 7, "Varnel", "black", "", "",
     "A Front cap for every key of Field 60."),
    ("Wrist rest", "Comfort", "24.90", 22, "Loomwick", "grey", "", "",
     "A soft pad, level with the front of the case. Wrists flat, no ache."),
    ("Desk mat", "Comfort", "19.90", 26, "Loomwick", "black", "", "",
     "Cloth on rubber. The board stays put when the round gets sweaty."),
    ("Magnetic switches (x10)", "Spares and Tools", "12.90", 40, "Ferrow", "blue", "", "linear",
     "Spares you pull out by hand. No soldering, no tools."),
    ("Magnetic switches (x70)", "Spares and Tools", "69.00", 12, "Ferrow", "blue", "", "linear",
     "A full board of spares, with nine left over. No soldering, no tools."),
    ("Tactile magnetic switches (x10)", "Spares and Tools", "14.90", 30, "Ferrow", "black", "", "tactile",
     "A small bump halfway down, so you feel the key fire. Same magnets, same no-tools swap."),
    ("Keycap puller", "Spares and Tools", "5.90", 60, "Ferrow", "blue", "", "",
     "Lifts a cap straight up, so you don't bend the stem under it."),
    ("USB-C cable, 1.8 m", "Spares and Tools", "12.90", 50, "Ferrow", "black", "", "",
     "The cable that comes in the box, as a spare."),
    ("Travel case", "Carry", "34.90", 15, "Loomwick", "black", "", "",
     "A hard shell cut to the shape of Field 60. Throw it in a backpack."),
]

# The words under each kind of gallery picture (<slug>-<kind>.png), for
# screen readers. {name} becomes the product's name.
GALLERY_ALT = {
    "apart": "{name}, its parts lifted apart",
    "close": "{name}, a closer look at the keys",
}

# Demo orders: (key, username, days ago, status, [(product slug, quantity)]).
# The key is written on the order as its payment reference, so a second run
# can tell the order already exists.
ORDERS = [
    ("DEMO-1", "user_demo", 27, "delivered", [("field-60", 1), ("grip-set-wasd-4-caps", 1)]),
    ("DEMO-2", "user_demo", 20, "delivered", [("wrist-rest", 1), ("desk-mat", 1)]),
    ("DEMO-3", "user_demo", 12, "cancelled", [("travel-case", 1)]),
    ("DEMO-4", "user_demo", 5, "shipped", [("movement-set-7-caps", 1), ("keycap-puller", 1)]),
    ("DEMO-5", "user_demo", 0.2, "pending", [("magnetic-switches-x10", 2)]),
    ("DEMO-6", "customer2", 22, "delivered", [("field-work", 1)]),
    ("DEMO-7", "customer2", 8, "shipped", [("front-set-full-board-61-caps", 1)]),
    ("DEMO-8", "customer3", 16, "delivered", [("field-60", 1), ("travel-case", 1)]),
    ("DEMO-9", "customer4", 9, "delivered", [("shell-keycap", 3), ("bar-keycap", 2)]),
    ("DEMO-10", "customer5", 3, "shipped", [("tactile-magnetic-switches-x10", 1), ("usb-c-cable-18-m", 1)]),
    ("DEMO-11", "customer5", 1, "pending", [("grip-keycap", 4)]),
]

# Where each demo customer's orders go.
ADDRESSES = {
    "user_demo": ("Demo User", "12 Ermou Street", "Athens", "105 63", "GR", "+30 210 000 0000"),
    "customer2": ("Lena Hart", "4 Canal Row", "Utrecht", "3511 AB", "NL", "+31 30 000 0000"),
    "customer3": ("Marco Riva", "Via Roma 8", "Turin", "10121", "IT", "+39 011 000 0000"),
    "customer4": ("Ana Sousa", "Rua Nova 21", "Porto", "4000-123", "PT", "+351 22 000 0000"),
    "customer5": ("Jonas Berg", "Storgatan 3", "Uppsala", "753 20", "SE", "+46 18 000 000"),
}

# A test card number the simulated payment accepts (see orders/services.py).
DEMO_CARD = "4242424242424242"

# Ratings: (username, product slug, stars, review, days ago).
RATINGS = [
    ("user_demo", "field-60", "5", "Light, quick and the rapid trigger is no gimmick.", 24),
    ("user_demo", "grip-set-wasd-4-caps", "4.5", "My fingers stay on WASD now.", 23),
    ("user_demo", "wrist-rest", "4", "Comfortable, a bit tall at first.", 17),
    ("user_demo", "desk-mat", "3.5", "Does the job. Edges curl for a few days.", 15),
    ("customer2", "field-work", "5", "My shoulders thank me after a long day.", 19),
    ("customer2", "front-keycap", "3", "Nice idea, hard to read in the dark.", 6),
    ("customer3", "field-60", "4.5", "Great board. Wish it came in black.", 13),
    ("customer3", "travel-case", "4", "Fits like a glove, latch is stiff.", 12),
    ("customer4", "shell-keycap", "5", "Looks amazing with the RGB on.", 7),
    ("customer4", "bar-keycap", "2.5", "The ridge is too subtle for me.", 6),
    ("customer5", "tactile-magnetic-switches-x10", "4", "Bump is crisp, easy swap.", 2),
    ("customer5", "usb-c-cable-18-m", "1.5", "Too stiff, keeps pulling the board.", 1),
]

# Searches: username -> [(term, days ago)]. Some find nothing, as real
# searches do; the dashboard shows those too.
SEARCHES = {
    "user_demo": [("field", 28), ("wrist rest", 21), ("Grip", 21), ("case", 13), ("switches", 6)],
    "customer2": [("split", 24), ("field", 23), ("front", 9), ("Varnel", 9)],
    "customer3": [("keyboard", 18), ("field", 17), ("travel", 16), ("blue keycap", 10)],
    "customer4": [("shell", 11), ("keycap", 10), ("clicky", 9)],
    "customer5": [("switches", 5), ("Ferrow", 4), ("cable", 3), ("grip", 1)],
}

# Product pages each person looked at. Each page is viewed one to three
# times on days spread over the last four weeks (see seed_views).
VIEWS = {
    "user_demo": ["field-60", "field-work", "grip-set-wasd-4-caps", "wrist-rest",
                  "desk-mat", "travel-case", "movement-set-7-caps", "magnetic-switches-x10"],
    "customer2": ["field-work", "field-60", "front-keycap", "front-set-full-board-61-caps",
                  "wrist-rest"],
    "customer3": ["field-60", "travel-case", "grip-keycap", "arc-keycap", "field-work"],
    "customer4": ["shell-keycap", "bar-keycap", "shell-set-full-board-61-caps", "step-keycap",
                  "field-60"],
    "customer5": ["tactile-magnetic-switches-x10", "magnetic-switches-x70", "usb-c-cable-18-m",
                  "grip-keycap", "keycap-puller", "field-60"],
}

# Wishlists: username -> product slugs.
WISHLISTS = {
    "user_demo": ["field-work", "shell-set-full-board-61-caps", "travel-case"],
    "customer2": ["desk-mat"],
    "customer3": ["field-work", "arc-keycap"],
    "customer5": ["magnetic-switches-x70"],
}


def is_demo_file(name, folder, stem):
    """True if `name` is a file this command saved as <folder><stem>.png.

    The storage may add random characters to a name (Django adds "_" and
    7 of them when the name is taken, Vercel Blob a "-" and more), and
    Blob stores the full URL. A file an admin uploaded has its own name
    and so never matches. (ponytail: an admin upload called exactly
    "desk-mat.png" would match; the demo names are the only known risk.)
    """
    path = urlparse(name).path.lstrip("/") if "://" in name else name
    return re.fullmatch(re.escape(folder + stem) + r"(?:[-_][A-Za-z0-9]{7,})?\.png", path) is not None


def ago(days):
    """The moment `days` days before now (days may be a fraction)."""
    return timezone.now() - timedelta(days=days)


def backdate(obj, field, days):
    """Move the time stored in `field` of `obj` to `days` days ago.

    Fields with auto_now_add always get "now" when a row is created, so the
    old time is written afterwards with update(), which skips that rule.
    """
    type(obj).objects.filter(pk=obj.pk).update(**{field: ago(days)})


class Command(BaseCommand):
    """The `seed_demo` command (Django finds it by this file's name)."""

    help = "Create a demo shop: catalogue, pictures, demo users and their activity."

    def add_arguments(self, parser):
        """The one option: put the newly drawn demo pictures in place."""
        parser.add_argument(
            "--refresh-images",
            action="store_true",
            help="Replace the pictures of the demo products that still hold the seeded ones.",
        )

    # atomic: either the whole seed is written or, on an error, none of it.
    @transaction.atomic
    def handle(self, *args, **options):
        """Create everything in order: each step needs the rows of the one before."""
        subcategories = self.seed_categories()
        brands = self.seed_brands()
        self.seed_products(subcategories, brands)
        if options["refresh_images"]:
            self.forget_demo_pictures()
        self.seed_pictures()
        users = self.seed_users()
        products = {p.slug: p for p in Product.objects.all()}
        self.seed_orders(users, products)
        self.seed_ratings(users, products)
        self.seed_searches(users)
        self.seed_views(users, products)
        self.seed_wishlists(users, products)
        # --verbosity 0 (used by the tests) keeps the command silent.
        if options["verbosity"] > 0:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Demo data ready: {Category.objects.count()} categories, "
                    f"{Product.objects.count()} products, {len(DEMO_USERS)} demo users, "
                    f"{Order.objects.count()} orders."
                )
            )

    def seed_categories(self):
        """Create the category tree; return the sub-categories by name."""
        subcategories = {}
        for parent_name, child_names in CATEGORIES.items():
            # get_or_create returns (object, created); we only need the object.
            # Rows are found by slug; `defaults` is used only when creating.
            parent, _ = Category.objects.get_or_create(
                slug=slugify(parent_name), defaults={"name": parent_name}
            )
            for child_name in child_names:
                child, _ = Category.objects.get_or_create(
                    slug=slugify(child_name),
                    defaults={"name": child_name, "parent": parent},
                )
                subcategories[child_name] = child
        return subcategories

    def seed_brands(self):
        """Create the brands; return them by name."""
        brands = {}
        for name in BRANDS:
            brands[name], _ = Brand.objects.get_or_create(
                slug=slugify(name), defaults={"name": name}
            )
        return brands

    def seed_products(self, subcategories, brands):
        """Create one product per row of PRODUCTS."""
        for name, category, price, stock, brand, colour, layout, switch, text in PRODUCTS:
            traits = {
                "brand": brands[brand],
                "colour": colour,
                "layout": layout,
                "switch_type": switch,
            }
            product, created = Product.objects.get_or_create(
                slug=slugify(name),
                defaults={
                    "name": name,
                    "description": text,
                    # Decimal from text keeps the price exact ("89.90").
                    "price": Decimal(price),
                    "stock": stock,
                    "category": subcategories[category],
                    **traits,
                },
            )
            # The first version of this seed made every product a white
            # Stagger one. A product still in that state gets its real
            # brand and traits; one the owner has edited is left alone.
            if not created and product.brand == brands["Stagger"] and product.colour == "white":
                Product.objects.filter(pk=product.pk).update(**traits)

    def forget_demo_pictures(self):
        """Take the seeded pictures off the demo products, so seed_pictures adds them anew.

        A main picture is taken off only if it is still the seeded file; a
        gallery only if every picture in it is. The old files are deleted
        after the transaction commits: if the seed fails and rolls back,
        the products still point at them, so they must stay.
        """
        old = []
        for product in Product.objects.filter(slug__in=[slugify(row[0]) for row in PRODUCTS]):
            if product.iso_image and is_demo_file(product.iso_image.name, "products/iso/", product.slug):
                old.append(product.iso_image.name)
                Product.objects.filter(pk=product.pk).update(iso_image="")
            gallery = list(product.images.all())
            if gallery and all(
                any(is_demo_file(p.image.name, "products/gallery/", f"{product.slug}-{kind}") for kind in GALLERY_ALT)
                for p in gallery
            ):
                old += [p.image.name for p in gallery]
                product.images.all().delete()
        transaction.on_commit(lambda: self.delete_unused(old))

    def delete_unused(self, names):
        """Delete each stored file no product or gallery row points at any more."""
        for name in names:
            if Product.objects.filter(iso_image=name).exists() or ProductImage.objects.filter(image=name).exists():
                continue
            try:
                default_storage.delete(name)
            except Exception as error:  # a file left behind costs a little space, nothing more
                self.stderr.write(f"Could not delete {name}: {error}")

    def seed_pictures(self):
        """Give each product without a picture its demo picture and gallery."""
        for product in Product.objects.all():
            main = IMAGES / f"{product.slug}.png"
            if not product.iso_image and main.exists():
                # save() hands the file to the default storage and stores
                # the name (or the Blob URL) it gets back on the product.
                with main.open("rb") as handle:
                    product.iso_image.save(main.name, File(handle), save=True)
            if product.images.exists():
                continue
            for order, kind in enumerate(GALLERY_ALT, start=1):
                path = IMAGES / f"{product.slug}-{kind}.png"
                if not path.exists():
                    continue
                picture = ProductImage(
                    product=product,
                    alt_text=GALLERY_ALT[kind].format(name=product.name),
                    order=order,
                )
                with path.open("rb") as handle:
                    picture.image.save(path.name, File(handle), save=True)

    def seed_users(self):
        """Create the demo accounts; return them by username."""
        User = get_user_model()
        users = {}
        for username, (role, joined) in DEMO_USERS.items():
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"role": role, "email": f"{username}@example.com"},
            )
            if created:
                # set_password stores a hash, never the plain text. Only on
                # creation, so a password changed later is not reset.
                user.set_password(DEMO_PASSWORD)
                user.date_joined = ago(joined)
                user.save()
            users[username] = user
        return users

    def seed_orders(self, users, products):
        """Place the demo orders through the real checkout.

        checkout() takes the user's cart, so the cart is set aside first
        and put back afterwards: a demo customer's own cart is kept.
        """
        for key, username, days, status, lines in ORDERS:
            if Order.objects.filter(payment_reference=key).exists():
                continue
            user = users[username]
            # Leave out a line the shop no longer has enough of, so the
            # checkout cannot fail and undo the whole seed.
            lines = [
                (products[slug], quantity)
                for slug, quantity in lines
                if slug in products and products[slug].is_active
                and products[slug].stock >= quantity
            ]
            if not lines:
                continue
            kept = list(CartItem.objects.filter(cart__user=user).values_list("product_id", "quantity"))
            CartItem.objects.filter(cart__user=user).delete()
            for product, quantity in lines:
                add_to_cart(user, product, quantity)
                # checkout() lowers the stock in the database; this keeps
                # our copy in step for the stock check of the next order.
                product.stock -= quantity
            name, line1, city, postcode, country, phone = ADDRESSES[username]
            order = checkout(
                user,
                {
                    "shipping_name": name,
                    # Joined the way the checkout form does it.
                    "shipping_address": f"{line1}\n{postcode} {city}\n{dict(COUNTRIES)[country]}",
                    "shipping_line1": line1,
                    "shipping_city": city,
                    "shipping_postcode": postcode,
                    "shipping_country": country,
                    "shipping_phone": phone,
                },
                card_number=DEMO_CARD,
            )
            for product_id, quantity in kept:
                CartItem.objects.create(cart=user.cart, product_id=product_id, quantity=quantity)
            Order.objects.filter(pk=order.pk).update(
                status=status, payment_reference=key, created_at=ago(days)
            )
            if status == Order.Status.CANCELLED:
                # A cancelled order gives its stock back.
                for product, quantity in lines:
                    Product.objects.filter(pk=product.pk).update(stock=F("stock") + quantity)
                    product.stock += quantity

    def seed_ratings(self, users, products):
        """Rate some products, with a short review each."""
        for username, slug, stars, review, days in RATINGS:
            # One rating per user and product: get_or_create finds it again.
            rating, created = Rating.objects.get_or_create(
                user=users[username],
                product=products[slug],
                defaults={"stars": Decimal(stars), "review": review},
            )
            if created:
                backdate(rating, "created_at", days)

    def seed_searches(self, users):
        """Log some searches, with the number of products each finds now."""
        for username, searches in SEARCHES.items():
            user = users[username]
            for term, days in searches:
                if SearchLog.objects.filter(user=user, term=term).exists():
                    continue
                # The same filter the search page uses, for a true count.
                params = QueryDict(mutable=True)
                params["q"] = term
                found = apply_filters(Product.objects.active(), params).count()
                log = SearchLog.objects.create(user=user, term=term, result_count=found)
                backdate(log, "created_at", days)

    def seed_views(self, users, products):
        """Record product page visits, spread over the last four weeks."""
        for i, (username, slugs) in enumerate(VIEWS.items()):
            user = users[username]
            for j, slug in enumerate(slugs):
                product = products[slug]
                if ProductView.objects.filter(user=user, product=product).exists():
                    continue
                # A fixed sum instead of random numbers: every run (and
                # every test) gets the same days. 1 to 3 visits, 0-27 days ago.
                for visit in range(1 + (i + j) % 3):
                    view = ProductView.objects.create(user=user, product=product)
                    backdate(view, "viewed_at", (i * 5 + j * 4 + visit * 9) % 28 + 0.5)

    def seed_wishlists(self, users, products):
        """Put a few products on wishlists."""
        for username, slugs in WISHLISTS.items():
            for slug in slugs:
                WishlistItem.objects.get_or_create(user=users[username], product=products[slug])
