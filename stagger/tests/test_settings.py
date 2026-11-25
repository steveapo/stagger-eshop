"""Tests that settings.py takes its values from environment variables."""

import importlib
import os
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase
from psycopg.conninfo import make_conninfo

import stagger.settings


def load_settings(env):
    """Re-run settings.py as if `env` were the only environment variables.

    The module is reloaded once more afterwards, with the real environment,
    so one test cannot leak its values into another.
    """
    try:
        with mock.patch.dict(os.environ, env, clear=True):
            return dict(vars(importlib.reload(stagger.settings)))
    finally:
        importlib.reload(stagger.settings)


# Made-up addresses in the shape the host provides. Nothing connects to them:
# settings.py only reads the address, it does not open a connection.
MAIN_URL = "postgres://user:pw@main.example.com:5432/shop"
DIRECT_URL = "postgres://user:pw@direct.example.com:5432/postgres"
POOLED_URL = "postgres://user:pw@pooler.example.com:6543/postgres"

# The smallest environment the live site can start with (DEBUG is off).
PRODUCTION_ENV = {"SECRET_KEY": "abc", "DATABASE_URL": MAIN_URL}


class SettingsFromEnvTests(SimpleTestCase):
    def test_secret_key_comes_from_env(self):
        settings = load_settings(PRODUCTION_ENV)
        self.assertEqual(settings["SECRET_KEY"], "abc")

    def test_debug_defaults_false(self):
        # DEBUG is missing from the environment, so it must be off.
        settings = load_settings(PRODUCTION_ENV)
        self.assertIs(settings["DEBUG"], False)


class DatabaseFromEnvTests(SimpleTestCase):
    def test_database_url_wins(self):
        settings = load_settings(
            {
                "SECRET_KEY": "abc",
                "DATABASE_URL": MAIN_URL,
                "POSTGRES_URL_NON_POOLING": DIRECT_URL,
            }
        )
        self.assertEqual(settings["DATABASES"]["default"]["HOST"], "main.example.com")

    def test_non_pooling_url_is_used_without_database_url(self):
        # POSTGRES_URL (the pooled address) is set too, and must be ignored.
        settings = load_settings(
            {
                "SECRET_KEY": "abc",
                "POSTGRES_URL": POOLED_URL,
                "POSTGRES_URL_NON_POOLING": DIRECT_URL,
            }
        )
        database = settings["DATABASES"]["default"]
        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(database["HOST"], "direct.example.com")

    def test_empty_database_url_counts_as_unset(self):
        # .env.example has an empty "DATABASE_URL=" line.
        settings = load_settings(
            {
                "SECRET_KEY": "abc",
                "DATABASE_URL": "",
                "POSTGRES_URL_NON_POOLING": DIRECT_URL,
            }
        )
        self.assertEqual(settings["DATABASES"]["default"]["HOST"], "direct.example.com")

    def test_sqlite_fallback_in_debug(self):
        settings = load_settings({"DEBUG": "True"})
        database = settings["DATABASES"]["default"]
        self.assertEqual(database["ENGINE"], "django.db.backends.sqlite3")
        self.assertTrue(str(database["NAME"]).endswith("db.sqlite3"))

    def test_no_database_without_debug_is_an_error(self):
        # The live site must not start on SQLite: its disk is read-only.
        with self.assertRaisesMessage(ImproperlyConfigured, "DATABASE_URL"):
            load_settings({"SECRET_KEY": "abc"})

    def test_unknown_url_parameters_are_dropped(self):
        # The host adds "supa=..." to its addresses. It is not a Postgres
        # connection option, and the database driver refuses to connect if it
        # is passed on. "sslmode" is a real option and must be kept.
        settings = load_settings(
            {
                "SECRET_KEY": "abc",
                "POSTGRES_URL_NON_POOLING": DIRECT_URL
                + "?sslmode=require&supa=base-pooler.x",
            }
        )
        database = settings["DATABASES"]["default"]
        self.assertEqual(database["OPTIONS"], {"sslmode": "require"})
        # The driver builds its connection string from OPTIONS; this raises
        # if an option it does not know is still in there.
        make_conninfo(**database["OPTIONS"])
