"""The markup formfeedback.js and clack.js read after a form is sent.

formfeedback.js scrolls to and focuses the first field marked
aria-invalid="true"; clack.js plays "error" for such a page and
"success" for a message-success notice. These tests pin that markup.
"""

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.tests.test_auth import STRONG_PASSWORD, registration_data

User = get_user_model()


def invalid_ids(html):
    """The ids of the inputs marked aria-invalid, in page order."""
    return [
        re.search(r'\sid="([^"]+)"', tag).group(1)
        for tag in re.findall(r"<input[^>]*>", html)
        if 'aria-invalid="true"' in tag
    ]


class FormFeedbackTests(TestCase):
    """Every page loads the script, and wrong fields are marked."""

    def test_every_page_loads_the_script(self):
        """base.html loads formfeedback.js, so every form gets it."""
        response = self.client.get(reverse("login"))

        self.assertContains(response, "js/formfeedback.js")

    def test_only_the_wrong_field_far_down_is_marked(self):
        """A mismatch in the last field marks that field, not the first one."""
        response = self.client.post(
            reverse("register"), registration_data(password2="something-else-42")
        )
        html = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(invalid_ids(html), ["id_password2"])

    def test_wrong_fields_are_marked_in_page_order(self):
        """Two wrong fields: both marked, the higher one first."""
        response = self.client.post(
            reverse("register"), registration_data(email="", last_name="")
        )

        self.assertEqual(
            invalid_ids(response.content.decode()), ["id_email", "id_last_name"]
        )

    def test_saved_profile_shows_a_success_notice(self):
        """The notice clack.js answers with the "success" sound."""
        user = User.objects.create_user(
            "maria", email="maria@example.com", password=STRONG_PASSWORD
        )
        self.client.force_login(user)
        response = self.client.post(
            reverse("profile"),
            {"first_name": "Maria", "last_name": "Pappa", "email": "maria@example.com"},
            follow=True,
        )

        self.assertContains(response, 'class="alert alert-success message message-success"')
