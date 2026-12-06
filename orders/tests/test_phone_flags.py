"""Tests for the checkout's phone calling code and the country flags."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.tests.test_models import make_product
from orders.forms import CheckoutForm, full_phone
from orders.models import COUNTRIES, DIAL_CODES, Order, flag
from orders.services import add_to_cart
from orders.tests.test_checkout import CHECKOUT_FORM

User = get_user_model()


class PhoneTests(TestCase):
    """The country's code goes in front of the number on save."""

    def clean_phone(self, phone, country="GR"):
        """The stored phone of a form, or its errors if it is invalid."""
        form = CheckoutForm({**CHECKOUT_FORM, "shipping_phone": phone,
                             "shipping_country": country})
        return form.cleaned_data["shipping_phone"] if form.is_valid() else form.errors

    def test_prefix_is_added(self):
        """Spaces, dashes and the leading trunk 0 go; the code goes in front."""
        self.assertEqual(self.clean_phone("210 000-0000"), "+30 2100000000")
        self.assertEqual(self.clean_phone("030 1234 5678", "DE"), "+49 3012345678")
        # Italian numbers keep their leading 0 after the code.
        self.assertEqual(self.clean_phone("06 1234 5678", "IT"), "+39 0612345678")

    def test_number_with_plus_is_kept(self):
        """A pasted international number is not given a second code."""
        self.assertEqual(self.clean_phone("+44 20 7946 0958"), "+44 20 7946 0958")
        self.assertEqual(self.clean_phone("0044 20 7946 0958"), "+44 20 7946 0958")

    def test_invalid_numbers_are_rejected(self):
        """Letters, too few or too many digits are errors on the field."""
        for phone in ("abc", "12", "210 abc 0000", "+30", "+0 210 000 0000",
                      "1234567890123456"):
            with self.subTest(phone=phone):
                errors = self.clean_phone(phone)
                self.assertIn("shipping_phone", errors)

    def test_full_phone_needs_a_country(self):
        """Without a country only a + number can be built."""
        self.assertIsNone(full_phone("210 000 0000", ""))
        self.assertEqual(full_phone("+30 210 000 0000", ""), "+30 210 000 0000")

    def test_every_country_has_a_dial_code(self):
        """The calling-code map covers every country of the select."""
        self.assertEqual(set(DIAL_CODES), {code for code, _ in COUNTRIES})
        for dial in DIAL_CODES.values():
            self.assertRegex(dial, r"^\+[1-9][0-9]{1,2}$")

    def test_prefix_box_shows_the_chosen_country(self):
        """The box shows the code of the country sent, else a placeholder."""
        html = str(CheckoutForm({**CHECKOUT_FORM, "shipping_country": "SE"})["shipping_phone"])
        self.assertIn('<span class="phone-prefix" id="id_shipping_phone_prefix">+46</span>', html)
        self.assertIn('autocomplete="tel-national"', html)
        self.assertIn('type="tel"', html)
        self.assertIn('aria-describedby="id_shipping_phone_prefix id_shipping_phone_helptext"', html)
        self.assertIn("&quot;GR&quot;: &quot;+30&quot;", html)  # the map for the script
        empty = str(CheckoutForm()["shipping_phone"])
        self.assertIn(">+…</span>", empty)

    def test_saved_number_is_split(self):
        """A saved + number fills the field without its code and picks the country."""
        form = CheckoutForm(initial={"shipping_phone": "+357 22 123456"})
        self.assertEqual(form["shipping_country"].value(), "CY")
        self.assertEqual(form["shipping_phone"].value(), "22 123456")
        self.assertIn(">+357</span>", str(form["shipping_phone"]))
        # Another country's number stays whole.
        form = CheckoutForm(initial={"shipping_country": "GR", "shipping_phone": "+44 20 7946"})
        self.assertEqual(form["shipping_phone"].value(), "+44 20 7946")


class FlagTests(TestCase):
    """Each country of the select shows its flag before its name."""

    def test_flag(self):
        """Two regional-indicator letters make the flag."""
        self.assertEqual(flag("GR"), "\U0001F1EC\U0001F1F7")

    def test_flags_are_rendered(self):
        """Every option carries its flag; the address keeps the bare name."""
        html = str(CheckoutForm()["shipping_country"])
        for code, name in COUNTRIES:
            self.assertIn(f'<option value="{code}">{flag(code)} {name}</option>', html)
        self.assertIn('<option value="" selected>Choose a country</option>', html)
        form = CheckoutForm(CHECKOUT_FORM)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertTrue(form.shipping()["shipping_address"].endswith("\nGreece"))


class CheckoutPhoneViewTests(TestCase):
    """Through the page: the full number is stored and shown."""

    def setUp(self):
        """A logged-in buyer with one product in the cart."""
        self.user = User.objects.create_user("maria", password="pw-12345678")
        self.client.force_login(self.user)
        add_to_cart(self.user, make_product(stock=5), 1)

    def test_stored_with_prefix_and_shown(self):
        """The confirmation page shows the number with its code."""
        response = self.client.post(reverse("checkout"),
                                    {**CHECKOUT_FORM, "shipping_phone": "210 000 0000"})
        order = Order.objects.get()
        self.assertEqual(order.shipping_phone, "+30 2100000000")
        self.assertContains(self.client.get(response.url), "+30 2100000000")

    def test_demo_button_is_hidden_without_js(self):
        """The demo button is sent hidden; only checkout.js shows it."""
        response = self.client.get(reverse("checkout"))
        self.assertContains(response, '<div class="demo-fill" data-demo-fill hidden>')
        self.assertContains(response, "js/checkout.js")

    def test_error_keeps_typed_number_and_code(self):
        """A form sent back with an error shows the typed digits and the code."""
        response = self.client.post(reverse("checkout"),
                                    {**CHECKOUT_FORM, "shipping_phone": "210 000 0000",
                                     "shipping_country": "FR", "card_cvc": "x"})
        self.assertContains(response, 'value="210 000 0000"')
        self.assertContains(response, ">+33</span>")
        self.assertFalse(Order.objects.exists())
