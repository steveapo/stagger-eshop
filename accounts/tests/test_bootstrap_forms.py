"""Tests for the Bootstrap form classes (accounts/templatetags/bootstrap_forms.py).

_form_fields.html prints every field through bs_label and bs_widget. The
classes must be added without losing what Django already puts on a field
for screen readers and for formfeedback.js.
"""

import re

from django import forms
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from accounts.templatetags.bootstrap_forms import bs_label, bs_widget
from accounts.tests.test_auth import registration_data


class SampleForm(forms.Form):
    """One field of each kind the filters treat differently."""

    name = forms.CharField(help_text="Your full name.")
    country = forms.ChoiceField(choices=[("cy", "Cyprus"), ("gr", "Greece")])
    agree = forms.BooleanField()
    picture = forms.FileField(required=False)


class FilterTests(SimpleTestCase):
    """The class each kind of field gets."""

    def test_text_input_gets_form_control(self):
        html = bs_widget(SampleForm()["name"])
        self.assertIn('class="form-control"', html)

    def test_select_gets_form_select(self):
        html = bs_widget(SampleForm()["country"])
        self.assertIn('class="form-select"', html)

    def test_checkbox_and_file_keep_the_browser_look(self):
        form = SampleForm()
        self.assertNotIn("class=", bs_widget(form["agree"]))
        self.assertNotIn("class=", bs_widget(form["picture"]))

    def test_label_gets_form_label(self):
        html = bs_label(SampleForm()["name"])
        self.assertIn('class="form-label"', html)
        self.assertIn('for="id_name"', html)

    def test_wrong_field_keeps_django_aria_attributes(self):
        """is-invalid is added; aria-invalid and aria-describedby stay."""
        form = SampleForm(data={"name": "", "country": "cy"})
        form.is_valid()
        html = bs_widget(form["name"])

        self.assertIn('class="form-control is-invalid"', html)
        self.assertIn('aria-invalid="true"', html)
        self.assertIn('aria-describedby="id_name_helptext id_name_error"', html)


class RenderedFormTests(TestCase):
    """The register page, rendered through _form_fields.html."""

    def test_error_list_is_invalid_feedback_with_its_id(self):
        response = self.client.post(
            reverse("register"), registration_data(password2="something-else-42")
        )
        html = response.content.decode()

        self.assertIn(
            '<ul class="errorlist invalid-feedback d-block" id="id_password2_error">', html
        )
        field = re.search(r'<input[^>]*id="id_password2"[^>]*>', html).group(0)
        self.assertIn("is-invalid", field)
        self.assertIn('aria-invalid="true"', field)
        self.assertIn("id_password2_error", field)

    def test_help_text_is_form_text(self):
        response = self.client.get(reverse("register"))

        self.assertContains(response, 'class="form-text helptext" id="id_username_helptext"')
