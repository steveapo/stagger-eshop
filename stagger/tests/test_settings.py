"""Tests that settings.py takes its values from environment variables."""

import importlib
import os
from unittest import mock

from django.test import SimpleTestCase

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


class SettingsFromEnvTests(SimpleTestCase):
    def test_secret_key_comes_from_env(self):
        settings = load_settings({"SECRET_KEY": "abc"})
        self.assertEqual(settings["SECRET_KEY"], "abc")

    def test_debug_defaults_false(self):
        # Only SECRET_KEY is set: DEBUG is missing, so it must be off.
        settings = load_settings({"SECRET_KEY": "abc"})
        self.assertIs(settings["DEBUG"], False)
