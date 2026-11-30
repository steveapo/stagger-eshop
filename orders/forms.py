"""Forms of the orders app: a quantity, and the checkout (address and card)."""

import re

from django import forms
from django.utils import timezone

from .models import Order


class QuantityForm(forms.Form):
    """One whole number from the request, checked before it is used.

    The form turns the text the browser sent into an int and rejects
    anything that is not one ("abc", "", "1.5") or that is negative.
    0 is allowed here because on the cart page it means "remove".
    """

    quantity = forms.IntegerField(min_value=0)


def luhn_ok(digits):
    """True if a string of digits passes the Luhn check of card numbers.

    From the right, every second digit is doubled (and 9 taken off when
    that gives two digits); the sum of all digits must end in 0. It
    catches every single mistyped digit and most swapped neighbours.
    """
    total = 0
    for position, char in enumerate(reversed(digits)):
        digit = int(char)
        if position % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


class CheckoutForm(forms.ModelForm):
    """Where to send the order, and the card that pays for it.

    The address fields are fields of Order. The card fields are declared
    here only: the form checks them, and form.save() is never called, so
    nothing writes them to the database. The view passes the card number
    to the simulated payment, which keeps only the brand and last digits.
    """

    # Required here, though blank on the model (older orders lack them).
    REQUIRED = ["shipping_line1", "shipping_city", "shipping_postcode",
                "shipping_country", "shipping_phone"]

    card_name = forms.CharField(
        label="Name on card", max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "cc-name"}),
    )
    card_number = forms.CharField(
        label="Card number", max_length=23,
        widget=forms.TextInput(attrs={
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
            "shipping_phone": forms.TextInput(attrs={"autocomplete": "tel", "type": "tel"}),
        }

    def __init__(self, *args, **kwargs):
        """Make the address parts the courier needs required."""
        super().__init__(*args, **kwargs)
        for name in self.REQUIRED:
            self.fields[name].required = True
        country = self.fields["shipping_country"]
        country.choices = [("", "Choose a country")] + list(country.choices)[1:]

    # The two groups of fields, for the two boxes of the page.
    def address_fields(self):
        """The bound address fields, in order."""
        return [self[name] for name in self.Meta.fields]

    def card_fields(self):
        """The bound card fields, in order."""
        return [self[name] for name in ("card_name", "card_number", "card_expiry", "card_cvc")]

    def clean_card_number(self):
        """Accept spaces and dashes, then 12 to 19 digits that pass Luhn."""
        digits = re.sub(r"[ -]", "", self.cleaned_data["card_number"])
        if not re.fullmatch(r"[0-9]{12,19}", digits):
            raise forms.ValidationError("Enter the card number: 12 to 19 digits.")
        if not luhn_ok(digits):
            raise forms.ValidationError("This card number is not valid. Check the digits.")
        return digits

    def clean_card_expiry(self):
        """MM/YY, not before this month (a card works to the end of its month)."""
        match = re.fullmatch(r"(0[1-9]|1[0-2]) ?/ ?([0-9]{2})", self.cleaned_data["card_expiry"].strip())
        if not match:
            raise forms.ValidationError("Enter the expiry date as MM/YY, for example 08/29.")
        month, year = int(match[1]), 2000 + int(match[2])
        today = timezone.localdate()
        if (year, month) < (today.year, today.month):
            raise forms.ValidationError("This card has expired.")
        return f"{month:02d}/{year % 100:02d}"

    def clean_card_cvc(self):
        """3 or 4 digits."""
        cvc = self.cleaned_data["card_cvc"].strip()
        if not re.fullmatch(r"[0-9]{3,4}", cvc):
            raise forms.ValidationError("Enter the 3 or 4 digits of the CVC.")
        return cvc

    def shipping(self):
        """The Order fields of a valid form, with the address joined into lines."""
        data = {name: self.cleaned_data[name] for name in self.Meta.fields}
        country = dict(self.fields["shipping_country"].choices)[data["shipping_country"]]
        lines = [data["shipping_line1"], data["shipping_line2"],
                 f"{data['shipping_postcode']} {data['shipping_city']}", country]
        data["shipping_address"] = "\n".join(line for line in lines if line)
        return data
