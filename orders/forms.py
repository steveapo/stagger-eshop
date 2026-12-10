"""Forms of the orders app: a quantity, and the checkout (address and card)."""

import json
import re

from django import forms
from django.utils import timezone
from django.utils.html import format_html

from .models import COUNTRIES, DIAL_CODES, Order, flag
from .services import CARD_MAX_DIGITS, card_brand

# Shown in front of the phone field while no country is chosen.
NO_DIAL_CODE = "+…"


class QuantityForm(forms.Form):
    """One whole number from the request, checked before it is used.

    The form turns the text the browser sent into an int and rejects
    anything that is not one ("abc", "", "1.5") or that is negative.
    0 is allowed here because on the cart page it means "remove".
    """

    quantity = forms.IntegerField(min_value=0)


class CardNumberInput(forms.TextInput):
    """A text box that never writes the typed card number back into the page.

    Like PasswordInput(render_value=False) for the CVC, but the digits stay
    visible while typing, so the grouping script of checkout.js still works.
    """

    def format_value(self, value):
        """Always render empty."""
        return None


class PhoneInput(forms.TextInput):
    """A phone input with the country's calling code in a box in front.

    The box is a <span>, not part of the input, so it cannot be typed over.
    The form sets dial_code to the code of the chosen country. The wrapper
    carries every code as JSON, so checkout.js can change the box as soon
    as another country is picked; without JS the box shows the code of the
    country the page was sent with.
    """

    input_type = "tel"
    dial_code = NO_DIAL_CODE

    def render(self, name, value, attrs=None, renderer=None):
        """The input inside a wrapper, after the calling-code box."""
        attrs = dict(attrs or {})
        prefix_id = f"{attrs.get('id', name)}_prefix"
        # The code is read out with the label; Django's own help text and
        # error ids stay after it.
        attrs["aria-describedby"] = " ".join(
            filter(None, [prefix_id, attrs.get("aria-describedby")])
        )
        return format_html(
            '<div class="phone-input" data-dial-codes="{}" data-empty="{}">'
            '<span class="phone-prefix" id="{}">{}</span>{}</div>',
            json.dumps(DIAL_CODES), NO_DIAL_CODE, prefix_id, self.dial_code,
            super().render(name, value, attrs, renderer),
        )


def full_phone(typed, country):
    """The international number for what was typed in the phone field.

    A number that starts with + (or 00) is already international and is
    kept as typed, apart from 00 becoming +. Otherwise spaces, dashes,
    dots and brackets go, the leading 0 of the national trunk prefix goes
    (Italy keeps it: it is part of its numbers), and the country's code
    goes in front: "210 000 0000" in Greece gives "+30 2100000000".
    Returns None when the result is not a plausible number: + then 7 to
    15 digits (the international maximum), the first one not 0.
    """
    typed = typed.strip()
    if typed.startswith("00"):
        typed = "+" + typed[2:]
    if typed.startswith("+"):
        number = typed
    else:
        digits = re.sub(r"[\s().-]", "", typed)
        if country != "IT":
            digits = digits.lstrip("0")
        if not country or not digits.isdigit():
            return None
        number = f"{DIAL_CODES[country]} {digits}"
    if not re.fullmatch(r"\+[1-9][0-9]{6,14}", re.sub(r"[\s().-]", "", number)):
        return None
    return number


class ShippingForm(forms.ModelForm):
    """Where to send an order: the address fields of Order.

    Used on its own to change the address of a pending order, and as the
    first half of CheckoutForm.
    """

    # Required here, though blank on the model (older orders lack them).
    REQUIRED = ["shipping_line1", "shipping_city", "shipping_postcode",
                "shipping_country", "shipping_phone"]

    class Meta:
        model = Order
        fields = ["shipping_name", "shipping_line1", "shipping_line2", "shipping_city",
                  "shipping_postcode", "shipping_country", "shipping_phone"]
        labels = {"shipping_name": "Full name", "shipping_line2": "Address line 2 (optional)"}
        widgets = {
            "shipping_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "shipping_line1": forms.TextInput(attrs={"autocomplete": "address-line1"}),
            "shipping_line2": forms.TextInput(attrs={"autocomplete": "address-line2"}),
            "shipping_city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
            "shipping_postcode": forms.TextInput(attrs={"autocomplete": "postal-code"}),
            "shipping_country": forms.Select(attrs={"autocomplete": "country"}),
            # tel-national: the browser fills in the number without the
            # country code, which the box in front of the field shows.
            "shipping_phone": PhoneInput(attrs={"autocomplete": "tel-national"}),
        }
        help_texts = {
            "shipping_phone": "The code of the country above goes in front. "
                              "A number starting with + is kept as it is.",
        }

    def __init__(self, *args, **kwargs):
        """Make the address parts required, add flags and the calling code."""
        super().__init__(*args, **kwargs)
        for name in self.REQUIRED:
            self.fields[name].required = True
        # The flag goes before each name, in the text of the <option>, so
        # the native <select> keeps its keyboard and screen-reader use.
        self.fields["shipping_country"].choices = [("", "Choose a country")] + [
            (code, f"{flag(code)} {name}") for code, name in COUNTRIES
        ]
        self.prefill_phone()

    def prefill_phone(self):
        """Show the calling code of the country the page is sent with.

        A saved number such as "+30 2100000000" is split: the code goes in
        the box, the rest in the field. If no country is known yet, the
        code of the saved number chooses it.
        """
        if self.is_bound:
            country = self.data.get(self.add_prefix("shipping_country"), "")
        else:
            country = self.initial.get("shipping_country", "")
            phone = self.initial.get("shipping_phone") or ""
            if phone.startswith("+") and not country:
                # The longest code first, so +35 never stands in for +357.
                for code, dial in sorted(DIAL_CODES.items(), key=lambda kv: -len(kv[1])):
                    if phone.startswith(dial):
                        country = self.initial["shipping_country"] = code
                        break
            dial = DIAL_CODES.get(country)
            if dial and phone.startswith(dial):
                self.initial["shipping_phone"] = phone[len(dial):].strip()
        # A copy of the widget belongs to this form, so setting it is safe.
        self.fields["shipping_phone"].widget.dial_code = DIAL_CODES.get(country, NO_DIAL_CODE)

    # The two groups of fields, for the two boxes of the page.
    def address_fields(self):
        """The bound address fields, in order."""
        return [self[name] for name in self.Meta.fields]

    def clean_shipping_phone(self):
        """Store the full international number (see full_phone)."""
        typed = self.cleaned_data["shipping_phone"]
        country = self.cleaned_data.get("shipping_country")
        if not country and not typed.strip().startswith(("+", "00")):
            # The country field already says what is missing.
            return typed
        number = full_phone(typed, country)
        if number is None:
            raise forms.ValidationError(
                "Enter a phone number of digits, for example 210 000 0000."
            )
        return number

    def shipping(self):
        """The Order fields of a valid form, with the address joined into lines."""
        data = {name: self.cleaned_data[name] for name in self.Meta.fields}
        country = dict(COUNTRIES)[data["shipping_country"]]  # the name, without the flag
        lines = [data["shipping_line1"], data["shipping_line2"],
                 f"{data['shipping_postcode']} {data['shipping_city']}", country]
        data["shipping_address"] = "\n".join(line for line in lines if line)
        return data


class CheckoutForm(ShippingForm):
    """Where to send the order, and the card that pays for it.

    The address fields are fields of Order. The card fields are declared
    here only: the form checks them, and form.save() is never called, so
    nothing writes them to the database. The view passes the card number
    to the simulated payment, which keeps only the brand and last digits.
    """

    card_name = forms.CharField(
        label="Name on card", max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "cc-name"}),
    )
    card_number = forms.CharField(
        label="Card number", max_length=23,
        widget=CardNumberInput(attrs={
            "autocomplete": "cc-number", "inputmode": "numeric",
            "placeholder": "1234 5678 9012 3456",
        }),
    )
    card_expiry = forms.CharField(
        label="Expiry (MM/YY)", max_length=7,
        widget=forms.TextInput(attrs={
            "autocomplete": "cc-exp", "inputmode": "numeric", "placeholder": "MM/YY",
        }),
    )
    card_cvc = forms.CharField(
        label="CVC", max_length=4,
        help_text="The 3 or 4 digits on the back of the card.",
        # render_value=False: when the form comes back with an error, the
        # CVC is not written into the page again; it is typed anew.
        widget=forms.PasswordInput(
            render_value=False, attrs={"autocomplete": "cc-csc", "inputmode": "numeric"}
        ),
    )

    def card_fields(self):
        """The bound card fields, in order."""
        return [self[name] for name in ("card_name", "card_number", "card_expiry", "card_cvc")]

    def clean_card_number(self):
        """Accept spaces and dashes, then 12 digits up to the brand's most.

        The payment is pretend, so any number of the right length is taken
        (no Luhn check): 1234 1234 1234 1234 pays like a real card. Only
        the decline test card of services.py is refused, at payment.
        """
        digits = re.sub(r"[ -]", "", self.cleaned_data["card_number"])
        if not digits.isdigit():
            raise forms.ValidationError("Enter the card number in digits only.")
        brand = card_brand(digits) if len(digits) >= 4 else "Card"
        most = CARD_MAX_DIGITS[brand]
        if not 12 <= len(digits) <= most:
            raise forms.ValidationError(f"Enter the card number: 12 to {most} digits.")
        return digits

    def clean_card_expiry(self):
        """MM/YY, not before this month (a card works to the end of its month).

        Also takes "0925", "09 / 25" and the "09/2025" some browsers fill in.
        """
        match = re.fullmatch(r"(0[1-9]|1[0-2]) ?/? ?(?:20)?([0-9]{2})",
                             self.cleaned_data["card_expiry"].strip())
        if not match:
            raise forms.ValidationError("Enter the expiry date as MM/YY, for example 08/29.")
        month, year = int(match[1]), 2000 + int(match[2])
        today = timezone.localdate()
        if (year, month) < (today.year, today.month):
            raise forms.ValidationError("This card has expired.")
        return f"{month:02d}/{year % 100:02d}"

    def full_clean(self):
        """After a failed check, say why the card number and CVC boxes are empty.

        Neither is ever written back into the page (CardNumberInput and
        render_value=False), so a form sent back for any other mistake shows
        them empty. Their help text then asks for them again, instead of
        leaving a silent blank. The name and expiry are kept.
        """
        super().full_clean()
        if not self._errors:
            return
        for name, what in (("card_number", "card number"), ("card_cvc", "CVC")):
            if name not in self._errors:
                # On the bound field: it copied the help text when it was made.
                self[name].help_text = f"For your safety the {what} is not kept. Type it again."

    def clean_card_cvc(self):
        """3 or 4 digits."""
        cvc = self.cleaned_data["card_cvc"].strip()
        if not re.fullmatch(r"[0-9]{3,4}", cvc):
            raise forms.ValidationError("Enter the 3 or 4 digits of the CVC.")
        return cvc
