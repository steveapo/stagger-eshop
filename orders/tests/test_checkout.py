"""Tests for checkout: turning a cart into an order, all or nothing."""

from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.urls import reverse

from catalog.models import Product
from catalog.tests.test_models import make_product
from orders.forms import CheckoutForm
from orders.models import CartItem, Order
from orders.services import (
    EmptyCartError,
    InsufficientStockError,
    add_to_cart,
    card_brand,
    checkout,
)

User = get_user_model()

SHIPPING = {"shipping_name": "Maria K.", "shipping_address": "1 Example Street, Athens"}


class CheckoutServiceTests(TestCase):
    """checkout() creates the order, takes the stock and empties the cart."""

    def setUp(self):
        """Every test needs a user and two products."""
        self.user = User.objects.create_user(username="maria", password="pw-for-tests")
        self.board = make_product(price=Decimal("129.90"), stock=5)
        self.caps = make_product(
            name="Dune Keycaps", slug="dune-keycaps", price=Decimal("39.50"), stock=10
        )

    def test_checkout_creates_order_items_and_decrements_stock(self):
        """One order line per cart line, with copied name and price."""
        add_to_cart(self.user, self.board, 2)
        add_to_cart(self.user, self.caps, 1)

        order = checkout(self.user, SHIPPING)

        self.assertEqual(order.user, self.user)
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(order.shipping_name, "Maria K.")
        # 2 x 129.90 + 1 x 39.50
        self.assertEqual(order.total, Decimal("299.30"))
        line = order.items.get(product=self.board)
        self.assertEqual(line.name_snapshot, "Alto 65")
        self.assertEqual(line.price_snapshot, Decimal("129.90"))
        self.assertEqual(line.quantity, 2)
        self.assertEqual(order.items.count(), 2)
        self.board.refresh_from_db()
        self.caps.refresh_from_db()
        self.assertEqual(self.board.stock, 3)
        self.assertEqual(self.caps.stock, 9)

    def test_checkout_empties_cart(self):
        """After a successful checkout the cart has no lines left."""
        add_to_cart(self.user, self.board, 1)
        checkout(self.user, SHIPPING)
        self.assertFalse(CartItem.objects.filter(cart__user=self.user).exists())

    def test_empty_cart_checkout_rejected(self):
        """Nothing in the cart means no order."""
        with self.assertRaises(EmptyCartError):
            checkout(self.user, SHIPPING)
        self.assertFalse(Order.objects.exists())

    def test_checkout_rolls_back_when_stock_drops(self):
        """If one line cannot be filled, nothing at all is changed.

        The keycaps sort after the board, so by the time checkout notices
        the problem it has already taken the board's stock. The rollback
        must give that back.
        """
        add_to_cart(self.user, self.board, 2)
        add_to_cart(self.user, self.caps, 5)
        # Somebody else bought keycaps in the meantime: only 3 are left.
        Product.objects.filter(pk=self.caps.pk).update(stock=3)

        with self.assertRaises(InsufficientStockError) as caught:
            checkout(self.user, SHIPPING)

        self.assertEqual(caught.exception.product, self.caps)
        self.assertFalse(Order.objects.exists())
        self.board.refresh_from_db()
        self.caps.refresh_from_db()
        self.assertEqual(self.board.stock, 5)  # given back by the rollback
        self.assertEqual(self.caps.stock, 3)  # unchanged, never negative
        # The cart is kept so the person can fix the quantity and try again.
        self.assertEqual(CartItem.objects.filter(cart__user=self.user).count(), 2)

    def test_price_change_after_checkout_does_not_alter_the_order(self):
        """The order keeps the price that was paid."""
        add_to_cart(self.user, self.board, 1)
        order = checkout(self.user, SHIPPING)
        Product.objects.filter(pk=self.board.pk).update(price=Decimal("999.00"))
        order.refresh_from_db()
        self.assertEqual(order.total, Decimal("129.90"))
        self.assertEqual(order.items.get().price_snapshot, Decimal("129.90"))


# A complete, valid checkout form: the address and the accepted test card.
CHECKOUT_FORM = {
    "shipping_name": "Maria Kosta",
    "shipping_line1": "1 Example Street",
    "shipping_line2": "Flat 3",
    "shipping_city": "Athens",
    "shipping_postcode": "10431",
    "shipping_country": "GR",
    "shipping_phone": "+30 210 000 0000",
    "card_name": "Maria Kosta",
    "card_number": "4242 4242 4242 4242",
    "card_expiry": "12/99",
    "card_cvc": "123",
}


class CardFormTests(TestCase):
    """The card checks of CheckoutForm, without a request."""

    def form(self, **changes):
        """A checkout form with some fields changed."""
        return CheckoutForm({**CHECKOUT_FORM, **changes})

    def test_any_number_of_the_right_length_is_taken(self):
        """No Luhn check: made-up numbers of 12 to 19 digits pass."""
        for number in ("1234 1234 1234 1234", "4242 4242 4242 4241",
                       "1234 5678 9012", "1234 5678 9012 3456 789"):
            with self.subTest(number=number):
                self.assertTrue(self.form(card_number=number).is_valid())

    def test_bad_card_number_is_refused(self):
        """Letters and a too short or too long number are errors."""
        for number in ("4242-abcd-4242-4242", "4242", "1234 5678 901",
                       "1234 5678 9012 3456 7890"):
            with self.subTest(number=number):
                self.assertIn("card_number", self.form(card_number=number).errors)

    def test_brand_lengths(self):
        """Visa and Mastercard stop at 16 digits, Amex at 15, others at 19."""
        for number in ("4242 4242 4242 4242 4", "5555 5555 5555 4444 1",
                       "3782 822463 10005 1"):
            with self.subTest(number=number):
                self.assertIn("card_number", self.form(card_number=number).errors)
        self.assertTrue(self.form(card_number="3782 822463 10005").is_valid())

    def test_spaces_and_dashes_are_allowed(self):
        """The number is kept as digits only."""
        form = self.form(card_number="4242-4242-4242-4242")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["card_number"], "4242424242424242")

    @patch("orders.forms.timezone.localdate", return_value=date(2026, 12, 1))
    def test_expiry(self, _today):
        """This month is still good; last month and nonsense are not."""
        self.assertTrue(self.form(card_expiry="12/26").is_valid())
        for expiry in ("11/26", "12/25", "13/30", "00/30", "9/25", "123"):
            with self.subTest(expiry=expiry):
                self.assertIn("card_expiry", self.form(card_expiry=expiry).errors)

    @patch("orders.forms.timezone.localdate", return_value=date(2026, 12, 1))
    def test_expiry_without_slash(self, _today):
        """Typed, pasted and browser-filled forms all become MM/YY."""
        for expiry in ("0927", "09/27", "09 / 27", "09/2027", "092027"):
            with self.subTest(expiry=expiry):
                form = self.form(card_expiry=expiry)
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["card_expiry"], "09/27")

    def test_cvc(self):
        """3 or 4 digits only."""
        self.assertTrue(self.form(card_cvc="1234").is_valid())
        for cvc in ("12", "12345", "abc"):
            with self.subTest(cvc=cvc):
                self.assertIn("card_cvc", self.form(card_cvc=cvc).errors)

    def test_brand(self):
        """The scheme is named from the first digits."""
        self.assertEqual(card_brand("4242424242424242"), "Visa")
        self.assertEqual(card_brand("5555555555554444"), "Mastercard")
        self.assertEqual(card_brand("2223003122003222"), "Mastercard")
        self.assertEqual(card_brand("378282246310005"), "Amex")
        self.assertEqual(card_brand("6011111111111117"), "Card")


class CheckoutViewTests(TestCase):
    """The checkout page: address, simulated payment, then the confirmation."""

    def setUp(self):
        """Every test needs a user with an address and a product."""
        self.user = User.objects.create_user(
            username="maria",
            password="pw-for-tests",
            first_name="Maria",
            last_name="Kosta",
            address_line="1 Example Street",
            city="Athens",
            postcode="10431",
            phone="2100000000",
        )
        self.product = make_product(stock=5)
        self.url = reverse("checkout")

    def pay(self, **changes):
        """Log in, put two of the product in the cart and send the form."""
        self.client.force_login(self.user)
        add_to_cart(self.user, self.product, 2)
        return self.client.post(self.url, {**CHECKOUT_FORM, **changes})

    def test_url_and_login(self):
        """The page lives at /checkout/ and needs a login."""
        self.assertEqual(self.url, "/checkout/")
        self.assertRedirects(
            self.client.get(self.url), f"{reverse('login')}?next=/checkout/"
        )
        response = self.client.post(self.url, CHECKOUT_FORM)
        self.assertRedirects(response, f"{reverse('login')}?next=/checkout/")
        self.assertFalse(Order.objects.exists())

    def test_form_is_prefilled_from_the_profile(self):
        """Name, address and phone come from the account, ready to be edited."""
        self.client.force_login(self.user)
        add_to_cart(self.user, self.product, 1)
        response = self.client.get(self.url)
        self.assertContains(response, 'value="Maria Kosta"')
        self.assertContains(response, 'value="1 Example Street"')
        self.assertContains(response, 'value="2100000000"')
        self.assertContains(response, "4242 4242 4242 4242")  # the test card note
        self.assertEqual(response["Cache-Control"].count("no-store"), 1)

    def test_form_is_prefilled_from_the_last_order(self):
        """After one order, the next checkout offers the same address."""
        self.pay()
        add_to_cart(self.user, self.product, 1)
        response = self.client.get(self.url)
        self.assertContains(response, 'value="Flat 3"')
        self.assertContains(response, '<option value="GR" selected>')
        # The card is never filled in.
        self.assertNotContains(response, 'value="4242')

    def test_happy_path(self):
        """A valid form pays, places the order and opens the confirmation."""
        response = self.pay()
        order = Order.objects.get()
        self.assertRedirects(response, reverse("order_confirmation", args=[order.pk]))
        self.assertEqual(order.total, Decimal("259.80"))
        self.assertEqual(order.shipping_line1, "1 Example Street")
        self.assertEqual(order.shipping_country, "GR")
        self.assertEqual(order.shipping_address, "1 Example Street\nFlat 3\n10431 Athens\nGreece")
        self.assertEqual(order.card_brand, "Visa")
        self.assertEqual(order.card_last4, "4242")
        self.assertRegex(order.payment_reference, r"^SIM-[0-9A-F]{12}$")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

        page = self.client.get(response.url)
        self.assertContains(page, "Payment received")
        self.assertContains(page, f"Order #{order.pk}")
        self.assertContains(page, "Visa &bull;&bull;&bull;&bull; 4242")
        self.assertContains(page, "10431 Athens")
        self.assertContains(page, "&euro;259.80")
        self.assertContains(page, reverse("order_detail", args=[order.pk]))
        self.assertContains(page, reverse("product_list"))

    def test_celebration_plays_only_on_the_first_view(self):
        """The paid animation is on the page once: not on a reload or the order page."""
        response = self.pay()
        order = Order.objects.get()
        first = self.client.get(response.url)
        self.assertContains(first, "paid-celebrate")
        self.assertTrue(first.context["celebrate"])
        # A reload: the same page, the same tick, but no animation.
        again = self.client.get(response.url)
        self.assertContains(again, "Payment received")
        self.assertContains(again, "paid-scene")
        self.assertNotContains(again, "paid-celebrate")
        detail = self.client.get(reverse("order_detail", args=[order.pk]))
        self.assertNotContains(detail, "paid-celebrate")

    def test_only_the_order_just_paid_celebrates(self):
        """The flag names one order: another order's confirmation stays still."""
        self.pay()
        order = Order.objects.get()
        session = self.client.session
        session["just_paid"] = order.pk + 1
        session.save()
        url = reverse("order_confirmation", args=[order.pk])
        self.assertNotContains(self.client.get(url), "paid-celebrate")

    def test_cart_is_emptied(self):
        """Paying turns the cart into the order."""
        self.pay()
        self.assertFalse(CartItem.objects.filter(cart__user=self.user).exists())

    def test_card_number_and_cvc_are_never_stored(self):
        """No column of any table holds the full number or the CVC."""
        self.pay(card_number="5555 5555 5555 4444", card_cvc="9876")
        order = Order.objects.get()
        self.assertEqual((order.card_brand, order.card_last4), ("Mastercard", "4444"))
        with connection.cursor() as cursor:
            for table in connection.introspection.table_names(cursor):
                cursor.execute(f'SELECT * FROM "{table}"')  # noqa: S608 (table names from the db)
                cells = [str(cell) for row in cursor.fetchall() for cell in row]
                with self.subTest(table=table):
                    # The long number may not appear inside any text; the
                    # short CVC may not be a value of its own (as part of a
                    # hash or a date it would be chance).
                    self.assertFalse([c for c in cells if "5555555555554444" in c
                                      or "5555 5555 5555 4444" in c])
                    self.assertNotIn("9876", cells)

    def test_any_card_number_pays(self):
        """A made-up number pays; the order keeps "Card" and the last four."""
        response = self.pay(card_number="1234 1234 1234 1234")
        order = Order.objects.get()
        self.assertRedirects(response, reverse("order_confirmation", args=[order.pk]))
        self.assertEqual((order.card_brand, order.card_last4), ("Card", "1234"))

    def test_card_errors_on_another_field_ask_for_the_cvc_again(self):
        """Sent back for another mistake, the empty CVC box says why."""
        response = self.pay(shipping_line1="")
        self.assertContains(response, "For your safety the CVC is not kept. Type it again.")
        self.assertNotContains(response, 'value="123"')
        # Card fields that were filled in carry no error of their own.
        form = response.context["form"]
        for name in ("card_number", "card_expiry", "card_cvc"):
            self.assertNotIn(name, form.errors)

    def test_short_number_and_expiry_errors_place_no_order(self):
        """A too short number or an expired card shows the form again."""
        for changes in ({"card_number": "4242 4242 424"}, {"card_expiry": "01/20"}):
            with self.subTest(changes=changes):
                response = self.pay(**changes)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors)
                self.assertFalse(Order.objects.exists())

    def test_declined_card(self):
        """The decline test card: a friendly error, no order, stock and cart kept."""
        response = self.pay(card_number="4000 0000 0000 0002")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "declined")
        self.assertNotContains(response, 'value="123"')  # the CVC is not shown again
        self.assertFalse(Order.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)
        self.assertEqual(CartItem.objects.get(cart__user=self.user).quantity, 2)

    def test_card_fields_are_hidden_from_error_reports(self):
        """A server error during checkout would show the card as stars."""
        response = self.pay()
        self.assertEqual(
            set(response.wsgi_request.sensitive_post_parameters), {"card_number", "card_cvc"}
        )

    def test_card_number_is_not_shown_again_but_name_and_expiry_are(self):
        """Sent back with an error, the number box is empty; the rest is kept."""
        response = self.pay(shipping_line1="", card_number="5555 5555 5555 4444")
        self.assertNotContains(response, "5555")
        self.assertContains(response, "For your safety the card number is not kept.")
        self.assertContains(response, f'value="{CHECKOUT_FORM["card_name"]}"')
        self.assertContains(response, f'value="{CHECKOUT_FORM["card_expiry"]}"')

    def test_missing_address_shows_the_form_again(self):
        """An empty address line is a form error, not an order."""
        response = self.pay(shipping_line1="")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_confirmation_is_only_for_the_owner(self):
        """Somebody else's confirmation page is a 404."""
        self.pay()
        order = Order.objects.get()
        other = User.objects.create_user(username="nikos", password="pw-for-tests")
        self.client.force_login(other)
        url = reverse("order_confirmation", args=[order.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout()
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_empty_cart_goes_back_to_the_cart_with_a_message(self):
        """EmptyCartError becomes a message, never a 500."""
        self.client.force_login(self.user)
        for response in (
            self.client.get(self.url, follow=True),
            self.client.post(self.url, CHECKOUT_FORM, follow=True),
        ):
            self.assertRedirects(response, reverse("cart"))
            self.assertContains(response, "cart is empty")
        self.assertFalse(Order.objects.exists())

    def test_stock_drop_goes_back_to_the_cart_with_a_message(self):
        """InsufficientStockError becomes a message, never a 500."""
        self.client.force_login(self.user)
        add_to_cart(self.user, self.product, 4)
        Product.objects.filter(pk=self.product.pk).update(stock=1)
        response = self.client.post(self.url, CHECKOUT_FORM, follow=True)
        self.assertRedirects(response, reverse("cart"))
        self.assertContains(response, "in stock")
        self.assertFalse(Order.objects.exists())


