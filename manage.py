#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys
from pathlib import Path


def load_env_file():
    """Copy KEY=value lines from a local .env file into the environment.

    Only for development: the live site gets real environment variables from
    the host and never runs manage.py to serve requests. Variables that are
    already set win, so `DEBUG=False python manage.py ...` still works.
    """
    env_file = Path(__file__).resolve().parent / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        # Skip blank lines, comments, and anything that is not KEY=value.
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        # Drop spaces, then quotes around the value: DEBUG="True" means True.
        value = value.strip().strip("'\"")
        os.environ.setdefault(key.strip(), value)


def main():
    """Run administrative tasks."""
    load_env_file()
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'stagger.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
