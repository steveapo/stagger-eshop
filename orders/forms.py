"""Forms of the orders app: a quantity and the shipping details."""

from django import forms

from .models import Order


class QuantityForm(forms.Form):
    """One whole number from the request, checked before it is used.

    The form turns the text the browser sent into an int and rejects
    anything that is not one ("abc", "", "1.5") or that is negative.
    0 is allowed here because on the cart page it means "remove".
    """

    quantity = forms.IntegerField(min_value=0)


class ShippingForm(forms.ModelForm):
    """Where to send the order. Both fields are required by the model."""

    class Meta:
        model = Order
        fields = ["shipping_name", "shipping_address"]
        labels = {
            "shipping_name": "Full name",
            "shipping_address": "Delivery address",
        }
        widgets = {"shipping_address": forms.Textarea(attrs={"rows": 3})}
