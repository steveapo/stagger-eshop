"""
Django settings for the Stagger shop.

Everything that differs between a laptop and the live site comes from
environment variables, so no secret is ever written in this file:

    SECRET_KEY             signing key (required unless DEBUG is on)
    DEBUG                  "True" switches on debug mode (default: off)
    ALLOWED_HOSTS          comma-separated host names
    CSRF_TRUSTED_ORIGINS   comma-separated origins, e.g. https://example.com
    DATABASE_URL           database address; without it POSTGRES_URL_NON_POOLING
                           is used, and with DEBUG on a local SQLite file
    BLOB_READ_WRITE_TOKEN  Vercel Blob token (default: store uploads on disk)

Locally, manage.py loads these from a .env file (see .env.example).
"""

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

# Project root: the folder that holds manage.py.
BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name):
    """Read a comma-separated env var as a list, e.g. "a.com, b.com"."""
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


# --- Core -------------------------------------------------------------------

# Debug is off unless the environment says exactly "True" (any letter case).
DEBUG = os.environ.get("DEBUG", "False").lower() == "true"

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "Set the SECRET_KEY environment variable "
            "(for local work: copy .env.example to .env)."
        )
    # Dev-only fallback. It is never used on the live site, where DEBUG is off.
    SECRET_KEY = "dev-only-key-not-for-production"

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    # Django's admin app, with its site replaced by ours (stagger/admin.py),
    # which lets in the administrator role only.
    "stagger.apps.StaggerAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Our apps, one per area of the shop.
    "accounts",
    "catalog",
    "engagement",
    "orders",
    "backoffice",
    "recommender",
    "analytics",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # WhiteNoise serves the static files itself; it must sit right after
    # SecurityMiddleware so it answers before the rest of the stack runs.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # Above everything that builds a page, so every page, redirect and
    # error page leaves with the policy header. It sits below WhiteNoise on
    # purpose: static files are our own fixed files, not pages, and
    # static/img/keyboard-60.svg carries a <style> block that the policy
    # would switch off if the picture itself were sent with the header.
    "stagger.middleware.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "stagger.urls"
WSGI_APPLICATION = "stagger.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Project-wide templates (base.html, error pages) live in templates/.
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "accounts.context_processors.shopping",
            ],
        },
    },
]

# --- Database ---------------------------------------------------------------

# A database address looks like postgres://user:password@host:5432/name.
# We take the first of these that is set ("or" also skips an empty
# DATABASE_URL= line in .env):
#
#   1. DATABASE_URL: an address we chose ourselves always wins.
#   2. POSTGRES_URL_NON_POOLING: set by the Supabase database on Vercel.
#
# Supabase also sets POSTGRES_URL, which goes through its connection pooler
# in "transaction mode": every transaction may land on a different database
# session. We use the non-pooling address instead, a plain session, because
#   - we keep a connection open and reuse it (conn_max_age below), and
#   - `migrate` needs one stable session from start to end.
DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get(
    "POSTGRES_URL_NON_POOLING"
)

if not DATABASE_URL:
    if not DEBUG:
        # Stop here rather than start the live site on SQLite: its disk is
        # read-only, so every write would fail later with a confusing error.
        raise ImproperlyConfigured(
            "No database address found. Set DATABASE_URL (or "
            "POSTGRES_URL_NON_POOLING, which the Supabase database on Vercel "
            "provides). Only DEBUG=True falls back to a local SQLite file."
        )
    # Development: a SQLite file next to manage.py is enough.
    DATABASE_URL = f"sqlite:///{BASE_DIR / 'db.sqlite3'}"

DATABASES = {
    # dj-database-url turns the address into Django's settings dictionary.
    # conn_max_age: reuse a connection for up to 10 minutes.
    # conn_health_checks: test a reused connection before each request and
    # reconnect if the database has closed it in the meantime (this happens
    # on a host that pauses the app between requests).
    "default": dj_database_url.parse(
        DATABASE_URL, conn_max_age=600, conn_health_checks=True
    )
}

# Everything after "?" in the address ends up in OPTIONS, and Django passes
# OPTIONS to the Postgres driver as connection options. Supabase adds
# "supa=base-pooler.x", which is not a Postgres option, and the driver then
# refuses to connect ('invalid connection option "supa"'). So we remove that
# one parameter; real options such as sslmode stay. (pop with a default does
# nothing when "supa" is not there.)
DATABASES["default"].get("OPTIONS", {}).pop("supa", None)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Passwords and login ----------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
AUTH_USER_MODEL = "accounts.User"

# URL names (see the urls.py files), not paths.
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"

# --- Language and time ------------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# --- Static files (our CSS, JS, images) and media (uploads) -----------------

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
# collectstatic copies every static file here; WhiteNoise serves this folder.
STATIC_ROOT = BASE_DIR / "staticfiles"
# Files in this folder are served from the top of the site, with no
# /static/ in front. Browsers ask for /favicon.ico on their own, whatever
# the page says, so that one file lives here.
WHITENOISE_ROOT = BASE_DIR / "static" / "root"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

BLOB_READ_WRITE_TOKEN = os.environ.get("BLOB_READ_WRITE_TOKEN", "")

STORAGES = {
    # "default" is where uploaded files (product images, avatars) go.
    # The host's disk is read-only, so with a token we upload to Vercel Blob;
    # without one (development) files are saved under media/.
    "default": {
        "BACKEND": (
            "stagger.storage.BlobStorage"
            if BLOB_READ_WRITE_TOKEN
            else "django.core.files.storage.FileSystemStorage"
        ),
    },
    # With DEBUG off (the live site), collectstatic gives every file a name
    # that contains a hash of its content, e.g. css/home.3f2a9c1b7e44.css,
    # and writes the list of new names to staticfiles/staticfiles.json.
    # {% static %} looks names up in that list, so a changed file gets a new
    # address and a browser can never keep showing an old copy. url() values
    # inside .css files are rewritten to the new names too.
    # WhiteNoise sends hashed files with a ten-year "immutable" cache header;
    # the pages themselves are not cached, so they always name the latest
    # files.
    # With DEBUG on (development and tests) names stay plain, so no
    # collectstatic run is needed first.
    # A {% static %} name missing from the list raises an error (Django's
    # default, kept on purpose): a typo shows up at once instead of a
    # silently broken page. Vercel runs collectstatic on every deploy and
    # keeps staticfiles.json next to the app (see README, Static files).
    # WhiteNoise also keeps a gzip copy of each static file.
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedStaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        ),
    },
}

# --- Security ---------------------------------------------------------------

# Sent on every response, in development too.
X_FRAME_OPTIONS = "DENY"  # nobody may show our pages inside a frame
SECURE_CONTENT_TYPE_NOSNIFF = True  # browsers must not guess file types

# HTTPS-only rules. They are skipped in debug mode because the local
# development server speaks plain http.
if not DEBUG:
    # The host terminates HTTPS and passes this header to tell us so.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True  # plain http:// is redirected to https://
    SESSION_COOKIE_SECURE = True  # cookies travel over HTTPS only
    CSRF_COOKIE_SECURE = True
    # HSTS: browsers remember for a year to use HTTPS only.
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
