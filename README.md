# Stagger

An online shop for mechanical keyboards and parts, built with Django 5.2 for
ITC4162. The full specification is in [docs/SRS.md](docs/SRS.md).

## Stack

- Python 3.13, Django 5.2 (LTS)
- Bootstrap 5 (pinned CDN build with integrity hashes)
- SQLite in development, PostgreSQL in production (`dj-database-url`, `psycopg`)
- WhiteNoise for static files, Gunicorn as a local production-style server
- Vercel Blob for uploaded images (`stagger/storage.py`), Pillow for image fields

Every package and its exact version is listed in `requirements.txt`.

## Project layout

| Path | What it holds |
|---|---|
| `stagger/` | Project settings, root URL table, WSGI entry point, Blob storage backend |
| `accounts/` | Users: registration, login, profile, roles |
| `catalog/` | Products, categories, brands; browsing, search, filters |
| `engagement/` | Ratings, reviews, wishlist |
| `orders/` | Cart, checkout, order history |
| `backoffice/` | In-site admin pages (under `/manage/`) |
| `recommender/` | Product suggestions (no pages of its own) |
| `analytics/` | Administrator statistics (under `/dashboard/admin/`) |
| `templates/` | Project-wide templates; `base.html` has the blocks `title`, `content`, `scripts` |
| `static/` | Project-wide CSS, JavaScript and images |

## Run it locally

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py runserver
```

Then open http://127.0.0.1:8000/.

`manage.py` reads the `.env` file, so the values in it apply to every
`manage.py` command. `.env` is git-ignored; `.env.example` is the template.

> **Do not run `migrate` yet against a database you want to keep.**
> The project will use a custom user model, which is not in the code yet.
> Django cannot switch user models on a database that already has tables, so
> wait until that model and its first migration are merged. Until then the
> site runs without a database (the home page needs none).

## Settings

All configuration comes from environment variables. Nothing secret is in the
code.

| Variable | Meaning | Default |
|---|---|---|
| `SECRET_KEY` | Django signing key | none; required unless `DEBUG=True` |
| `DEBUG` | `True` turns on debug mode | `False` |
| `ALLOWED_HOSTS` | Comma-separated host names | empty |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated origins, with `https://` | empty |
| `DATABASE_URL` | Database address | local `db.sqlite3` |
| `BLOB_READ_WRITE_TOKEN` | Vercel Blob token | empty: uploads go to `media/` |

When `DEBUG` is off, the settings also turn on the HTTPS redirect, secure
cookies and HSTS. `X_FRAME_OPTIONS = "DENY"` and the no-sniff header are
always on.

## Tests

```bash
python manage.py test
```

Run the tests with the development `.env` (`DEBUG=True`). With `DEBUG` off the
HTTPS redirect is active and the test client, which uses plain http, would get
redirects instead of pages.

To check the production settings:

```bash
DEBUG=False SECRET_KEY=a-long-random-value python manage.py check --deploy
```

## Uploaded images

The production host has a read-only disk, so uploads cannot be saved to a
folder. When `BLOB_READ_WRITE_TOKEN` is set, `STORAGES["default"]` points to
`stagger.storage.BlobStorage`, which sends each file to Vercel Blob with one
HTTP `PUT` and stores the public URL it gets back. Without the token Django
saves files under `media/` as usual.

Two limits to keep in mind:

- A request to the host may be at most 4.5 MB, so upload forms must reject
  larger images.
- The stored value is the full Blob URL, which is longer than Django's default
  of 100 characters for file fields. Image fields need `max_length=255`.

## Deploy (Vercel)

The site is deployed on Vercel from this repository.

- **Entry point:** Vercel finds the app through `WSGI_APPLICATION` in
  `stagger/settings.py`, which points to `application` in `stagger/wsgi.py`.
- **Python version:** `.python-version`.
- **Build step:** `vercel.json` runs `python manage.py collectstatic --noinput`,
  which copies all static files into `staticfiles/` for WhiteNoise to serve.
- **Database:** a Postgres database from the Vercel Marketplace; its address is
  given to the app as `DATABASE_URL`.
- **Images:** a public Vercel Blob store; its token is `BLOB_READ_WRITE_TOKEN`.

Environment variables to set in the Vercel project:

| Variable | Value |
|---|---|
| `SECRET_KEY` | a long random string |
| `ALLOWED_HOSTS` | the exact production host, e.g. `your-project.vercel.app` (plus a custom domain, if any) |
| `CSRF_TRUSTED_ORIGINS` | the same host with its scheme, e.g. `https://your-project.vercel.app` |
| `DATABASE_URL` | the Postgres connection string |
| `BLOB_READ_WRITE_TOKEN` | added by Vercel when the Blob store is connected |

Do not use a wildcard such as `.vercel.app` or `https://*.vercel.app`: every
site hosted on Vercel, including somebody else's, would then count as trusted.

`DEBUG` is left unset, so it is off.

Migrations are not run on request. Run them from your own machine against the
production database:

```bash
DATABASE_URL="postgres://..." python manage.py migrate
```
