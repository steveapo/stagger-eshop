"""The half-star migration must keep the ratings already in the database."""

from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

# The migration before half stars, and the one that adds them.
BEFORE = [("engagement", "0001_initial")]
AFTER = [("engagement", "0002_half_star_ratings")]


class HalfStarMigrationTests(TransactionTestCase):
    """Go back to whole stars, store a rating, then migrate forward."""

    def migrate(self, targets):
        """Move the test database to `targets`; return the app registry there."""
        executor = MigrationExecutor(connection)
        # The executor caches what it knows; reload it after every move.
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def tearDown(self):
        """Leave the database fully migrated for the tests that follow."""
        self.migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())

    def test_existing_whole_star_rating_survives(self):
        old_apps = self.migrate(BEFORE)
        # The models as they were at 0001 (stars was a whole number then).
        User = old_apps.get_model("accounts", "User")
        Brand = old_apps.get_model("catalog", "Brand")
        Category = old_apps.get_model("catalog", "Category")
        Product = old_apps.get_model("catalog", "Product")
        Rating = old_apps.get_model("engagement", "Rating")
        user = User.objects.create(username="maria")
        product = Product.objects.create(
            name="Alto 60",
            slug="alto-60",
            brand=Brand.objects.create(name="Keyforge", slug="keyforge"),
            category=Category.objects.create(name="Keyboards", slug="keyboards"),
            price=Decimal("99.00"),
        )
        Rating.objects.create(user=user, product=product, stars=4, review="Solid.")

        new_apps = self.migrate(AFTER)

        rating = new_apps.get_model("engagement", "Rating").objects.get()
        self.assertEqual(rating.stars, Decimal("4.0"))
        self.assertEqual(rating.review, "Solid.")
