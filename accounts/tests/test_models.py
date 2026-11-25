"""Tests for the user model and its role helpers."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import User


class UserModelTests(TestCase):
    """The custom user stores a role and answers simple role questions."""

    def test_custom_user_model_is_active(self):
        """Django must use our model, not its built-in one."""
        self.assertIs(get_user_model(), User)

    def test_new_user_has_user_role(self):
        """Somebody who registers is a plain user until promoted."""
        user = User.objects.create_user(username="maria", password="pw-for-tests")
        self.assertEqual(user.role, User.Role.USER)
        self.assertFalse(user.is_administrator)
        self.assertFalse(user.is_staff_role)

    def test_privileged_user_is_staff_role_only(self):
        """A privileged user edits the catalogue but is not an administrator."""
        user = User(username="nikos", role=User.Role.PRIVILEGED)
        self.assertFalse(user.is_administrator)
        self.assertTrue(user.is_staff_role)

    def test_administrator_has_both_properties(self):
        """An administrator can do everything a privileged user can."""
        user = User(username="eleni", role=User.Role.ADMIN)
        self.assertTrue(user.is_administrator)
        self.assertTrue(user.is_staff_role)

    def test_avatar_and_contact_fields_are_optional(self):
        """Only the username and password are needed to create an account."""
        user = User.objects.create_user(username="kostas", password="pw-for-tests")
        self.assertFalse(user.avatar)
        self.assertEqual(user.phone, "")
        self.assertEqual(user.city, "")
