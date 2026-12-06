"""Tests for the menu bar in base.html: the cart icon and the account menu."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class LoggedInNavTests(TestCase):
    """A logged-in visitor gets the bag icon and the account menu."""

    def setUp(self):
        self.user = User.objects.create_user(username="maria", password="x")
        self.client.force_login(self.user)

    def test_cart_is_an_icon_with_a_name(self):
        """The cart link shows the bag and keeps "Cart" as its accessible name."""
        response = self.client.get(reverse("home"))

        self.assertContains(response, 'aria-label="Cart"')
        self.assertContains(response, 'id="mini-cart"')

    def test_initial_when_there_is_no_avatar(self):
        """Without a picture the button shows the username's first letter."""
        response = self.client.get(reverse("home"))

        self.assertContains(response, 'data-account-button')
        self.assertContains(response, '<span class="avatar" aria-hidden="true">M</span>', html=True)

    def test_picture_when_there_is_an_avatar(self):
        """With a picture the button shows it."""
        self.user.avatar.name = "avatars/maria.png"
        self.user.save()

        response = self.client.get(reverse("home"))

        self.assertContains(response, "avatars/maria.png")
        self.assertNotContains(response, '<span class="avatar" aria-hidden="true">M</span>', html=True)

    def test_menu_holds_the_account_links(self):
        """Dashboard, Orders, Settings and Profile are items of the menu."""
        response = self.client.get(reverse("home"))
        menu = response.content.decode().split('id="account-menu"')[1].split("</ul>")[0]

        for name in ["dashboard", "order_list", "settings", "profile"]:
            self.assertIn(f'href="{reverse(name)}"', menu)
        for word in ["Dashboard", "Orders", "Settings", "Profile", "Log out"]:
            self.assertIn(word, menu)

    def test_logout_is_still_a_post_form(self):
        """Log out is a POST form with a CSRF token, inside the menu."""
        response = self.client.get(reverse("home"))
        menu = response.content.decode().split('id="account-menu"')[1].split("</ul>")[0]

        self.assertIn(f'<form method="post" action="{reverse("logout")}">', menu)
        self.assertIn("csrfmiddlewaretoken", menu)

    def test_menu_is_a_bootstrap_dropdown(self):
        """Bootstrap's dropdown opens the menu: toggle, list and items."""
        response = self.client.get(reverse("home"))
        html = response.content.decode()
        menu = html.split('id="account-menu"')[1].split("</ul>")[0]

        self.assertIn('data-bs-toggle="dropdown"', html)
        self.assertIn('class="dropdown-menu dropdown-menu-end account-menu"', html)
        self.assertEqual(menu.count('class="dropdown-item"'), 5)
        self.assertIn('class="dropdown-divider"', menu)
        # Bootstrap now does the job of the old script.
        self.assertNotContains(response, "js/accountmenu.js")

    def test_current_page_is_marked_in_the_menu(self):
        """aria-current still marks the open page."""
        response = self.client.get(reverse("dashboard"))

        self.assertContains(response, f'href="{reverse("dashboard")}" aria-current="page"')


class LoggedOutNavTests(TestCase):
    """A visitor who is not logged in keeps the plain links."""

    def test_plain_links_and_no_menu(self):
        response = self.client.get(reverse("home"))

        self.assertContains(response, f'<a class="nav-link" href="{reverse("cart")}" >Cart</a>', html=True)
        self.assertContains(response, ">Log in</a>")
        self.assertContains(response, ">Register</a>")
        self.assertNotContains(response, "data-account-button")
