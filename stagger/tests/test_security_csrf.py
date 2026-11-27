"""Cross-site request forgery (CSRF): no POST works without the page's token.

The attack: a logged-in person visits another website, and that site makes
their browser send a POST to our shop (a hidden form that submits itself).
The browser adds the shop's session cookie on its own, so the request looks
like it came from the person. Django's defence is a secret token that only
our own pages know; a POST without it is answered 403 before any view runs.

The list of URLs comes from ROUTES in test_security_permissions.py: every
route that has a POST line there is tried here, so a new form is covered
as soon as it is added to that table.
"""

from django.conf import settings
from django.test import Client, TestCase, override_settings
from django.urls import URLResolver, get_resolver, reverse

from accounts.models import User
from catalog.models import Product

from .test_security_permissions import PASSWORD, ROLES, ROUTES, Route, RouteTestCase

# Login is not in ROUTES as a POST (it stores no shop data), but a forged
# login is an attack too: it would log the victim in to the attacker's account.
LOGIN_ROUTE = Route(
    get=(),
    post=(),
    data=lambda case, user: {"username": "admin-person", "password": PASSWORD},
)


def all_views(patterns):
    """List the view function behind every route, walking into include()."""
    views = []
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            views += all_views(pattern.url_patterns)
        else:
            views.append(pattern.callback)
    return views


class CsrfTests(RouteTestCase):
    """Every state-changing URL, posted to without a token."""

    def test_post_without_token_is_refused_everywhere(self):
        """Attack: another website submits a form to the shop in the victim's name.

        The data sent is valid and the administrator is allowed to do all of
        it, so the only thing wrong with each request is the missing token.
        Tried for the anonymous visitor and every role.
        """
        posts = {name: route for name, route in ROUTES.items() if route.post}
        posts["login"] = LOGIN_ROUTE
        # Guard against the table being emptied by mistake.
        self.assertGreater(len(posts), 20)
        for name, route in posts.items():
            for role in ROLES:
                with self.subTest(url=name, role=role or "anonymous"):
                    response = self.ask(
                        name, route, role, "POST", enforce_csrf_checks=True
                    )
                    self.assertEqual(response.status_code, 403)

    def test_refused_post_did_not_do_its_work(self):
        """Attack: a forged "delete product" sent from an administrator's browser.

        The 403 must come before the view: the product is still there.
        """
        route = ROUTES["manage_product_delete"]
        before = Product.objects.count()
        self.ask(
            "manage_product_delete", route, User.Role.ADMIN, "POST",
            enforce_csrf_checks=True,
        )
        # The route created one spare product to aim at; it must have survived.
        self.assertEqual(Product.objects.count(), before + 1)

    def test_post_with_the_token_from_the_page_is_accepted(self):
        """The other side of the rule: our own form, which carries the token, works.

        Shows that the 403s above are about the token and nothing else.
        """
        client = Client(enforce_csrf_checks=True)
        # Loading the page sets the CSRF cookie and puts the token in the form.
        page = client.get(reverse("login"))
        token = page.context["csrf_token"]
        response = client.post(
            reverse("login"),
            {
                "username": "admin-person",
                "password": PASSWORD,
                "csrfmiddlewaretoken": str(token),
            },
        )
        self.assertRedirects(response, reverse("dashboard"))

    def test_forged_logout_is_refused(self):
        """Attack: an image tag or hidden form that logs the victim out.

        Logout accepts POST only (a GET gets 405) and the POST needs the
        token, so another site cannot end somebody's session.
        """
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.users[User.Role.USER])
        self.assertEqual(client.get(reverse("logout")).status_code, 405)
        self.assertEqual(client.post(reverse("logout")).status_code, 403)
        # Still logged in: the dashboard opens.
        self.assertEqual(client.get(reverse("dashboard")).status_code, 200)


@override_settings(SECURE_SSL_REDIRECT=False)
class CsrfConfigurationTests(TestCase):
    """The check is switched on for the whole site and nowhere switched off."""

    def test_csrf_middleware_is_installed(self):
        """Attack surface: without this middleware no POST would be checked at all."""
        self.assertIn("django.middleware.csrf.CsrfViewMiddleware", settings.MIDDLEWARE)

    def test_no_view_is_csrf_exempt(self):
        """Attack: a view that opted out of the check with @csrf_exempt.

        The decorator marks the view function with csrf_exempt = True. No
        route of the site, Django's admin included, may carry that mark.
        """
        views = all_views(get_resolver().url_patterns)
        self.assertGreater(len(views), 30)
        exempt = [view.__qualname__ for view in views if getattr(view, "csrf_exempt", False)]
        self.assertEqual(exempt, [])
