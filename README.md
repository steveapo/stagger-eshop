# Stagger

An online shop for mechanical keyboards and parts, built with Django 5.2 for
ITC4162. The full specification is in [docs/SRS.md](docs/SRS.md).

## Stack

- Python 3.13, Django 5.2 (LTS)
- Bootstrap 5 (pinned CDN build with integrity hashes)
- SQLite in development, PostgreSQL on Supabase in production
  (`dj-database-url`, `psycopg`)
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
| `DATABASE_URL` | Database address | see below |
| `POSTGRES_URL_NON_POOLING` | Database address set by Supabase; used when `DATABASE_URL` is empty | none |
| `BLOB_READ_WRITE_TOKEN` | Vercel Blob token | empty: uploads go to `media/` |
| `SPIKE_UPLOAD_ENABLED` | `True` shows the temporary upload check at `/spike/upload/` | `False` |

The database is found in this order:

1. `DATABASE_URL`, if set. An address you chose yourself always wins.
2. `POSTGRES_URL_NON_POOLING`, which the Supabase database sets on the live
   site.
3. The local file `db.sqlite3`, only when `DEBUG=True`.

With `DEBUG` off and neither address set, the site refuses to start
(`ImproperlyConfigured`). That is on purpose: the live disk is read-only, so
SQLite there would fail on the first write.

Supabase also sets `POSTGRES_URL`. It is not used. That address goes through a
connection pooler in transaction mode, where each transaction may land on a
different database session. The settings keep a connection open and reuse it
(`conn_max_age`), and `migrate` needs one stable session, so the non-pooling
address is the right one.

Supabase adds the parameter `supa=...` to its addresses. It is not a Postgres
connection option, and the database driver refuses to connect when it is given
an option it does not know, so the settings remove that one parameter. Real
options such as `sslmode` are kept.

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
DEBUG=False SECRET_KEY=a-long-random-value DATABASE_URL=sqlite:///db.sqlite3 python manage.py check --deploy
```

`DATABASE_URL` is given here because the settings refuse to start without a
database address when `DEBUG` is off. The check does not open a connection.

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

The site is deployed on Vercel from this repository. Vercel runs the app as a
function: a copy of the app is started when a request arrives and may be
stopped when the site is idle.

### Framework Preset

In the Vercel project (Settings, Build and Deployment) the **Framework
Preset** must be **Django**. A project created with `vercel project add` gets
the preset "Other": the repository is then built as a folder of static files,
Django never runs, and `/` answers with Vercel's own 404 page. Set the preset
to Django and redeploy.

### What Vercel reads from the repository

| File | What Vercel does with it |
|---|---|
| `manage.py` | With the Django preset, Vercel finds the settings module through it. |
| `stagger/settings.py` | `WSGI_APPLICATION = "stagger.wsgi.application"` names the entry point. Because `STATIC_ROOT` is set, the build runs `collectstatic` on its own. |
| `stagger/wsgi.py` | Holds `application`, the object Vercel calls for every request. |
| `requirements.txt` | The packages installed during the build. |
| `.python-version` | The Python version (3.13). Vercel supports 3.12, 3.13 and 3.14. |
| `vercel.json` | Project configuration, see below. |

### `vercel.json`

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json"
}
```

- `$schema` is the address of the list of allowed fields. Editors use it to
  check the file and suggest field names; Vercel itself ignores it.

Nothing else is needed. There is no `buildCommand`, because Vercel already
runs `collectstatic`, and no `builds`, `rewrites` or `functions`, because the
entry point is found through `settings.py`.

### Static files

During the build `collectstatic` copies every static file into `staticfiles/`
(`STATIC_ROOT`). On Vercel those files are then served by Vercel's own file
servers under `/static/`, before a request reaches Django. WhiteNoise stays in
`MIDDLEWARE` so the same files are also served when the app runs anywhere
else: `runserver`, Gunicorn, or another host.

### Limits of the host

- The disk is read-only (only `/tmp` can be written, and it is not kept), so
  uploads go to Vercel Blob and the database must be Postgres, not SQLite.
- A request or a response body may be at most 4.5 MB. Upload forms accept
  images up to 4 MB.
- The installed app may be at most 500 MB; this project is far below that.
- A request may run for at most 300 seconds.

### Services

- **Database:** a Supabase Postgres database added from the Vercel
  Marketplace. Connecting it to the project sets `POSTGRES_URL_NON_POOLING`
  (used by the settings), `POSTGRES_URL` (pooled, not used) and some others.
  It does **not** set `DATABASE_URL`.
- **Images:** a **public** Vercel Blob store. Connecting it to the project sets
  `BLOB_READ_WRITE_TOKEN`. The store must be public because product images are
  shown to every visitor through their URL.

### Environment variables

Set these in the Vercel project (Settings, Environment Variables):

| Variable | Value |
|---|---|
| `SECRET_KEY` | a long random string |
| `ALLOWED_HOSTS` | the exact production host, e.g. `your-project.vercel.app` (plus a custom domain, if any) |
| `CSRF_TRUSTED_ORIGINS` | the same host with its scheme, e.g. `https://your-project.vercel.app` |
| `POSTGRES_URL_NON_POOLING` | set by Vercel when the Supabase database is connected; nothing to type |
| `DATABASE_URL` | leave it out, unless the site should use a different database |
| `BLOB_READ_WRITE_TOKEN` | set by Vercel when the Blob store is connected |
| `SPIKE_UPLOAD_ENABLED` | `True` only while checking uploads (see below); otherwise leave it out |

Do not use a wildcard such as `.vercel.app` or `https://*.vercel.app`: every
site hosted on Vercel, including somebody else's, would then count as trusted.

`DEBUG` is left unset, so it is off.

A changed variable applies only to new deployments: redeploy after editing one.

### Migrations

Migrations are not run on request or during the build. Run them from your own
machine against the production database. Copy the value of
`POSTGRES_URL_NON_POOLING` from the Vercel project (Settings, Environment
Variables) and pass it as `DATABASE_URL`:

```bash
DATABASE_URL="<value of POSTGRES_URL_NON_POOLING>" python manage.py migrate
```

Use the non-pooling address, not `POSTGRES_URL`: `migrate` needs one database
session from start to end, which the pooled address does not give. The address
contains the database password, so never commit it or paste it anywhere.

### Checking a new deployment

1. Open `https://<host>/`: the home page loads over HTTPS and its CSS is
   applied (static files work).
2. Run the `migrate` command above: it ends without an error (the database is
   reachable).
3. Set `SPIKE_UPLOAD_ENABLED=True`, redeploy, open
   `https://<host>/spike/upload/` and upload a small image. The page shows a
   URL on `public.blob.vercel-storage.com` and the image itself.
4. Remove `SPIKE_UPLOAD_ENABLED` and redeploy. The page now answers 404.

The upload check (`stagger/spike.py`) is temporary. While it is on, anyone who
knows the address can upload, so step 4 is not optional. The file is deleted
once the deployment is proven.
