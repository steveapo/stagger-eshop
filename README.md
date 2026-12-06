# Stagger

An online shop for mechanical keyboards and parts, built with Django 5.2 for
ITC4162. Visitors browse and search the catalogue, keep a cart, place orders,
rate and review products and keep a wishlist. Staff edit the catalogue on the
site's own management pages, and the administrator has a statistics page. The
full specification is in [docs/SRS.md](docs/SRS.md).

## Stack

- Python 3.13, Django 5.2 (LTS)
- Bootstrap 5 and Chart.js (pinned CDN builds with integrity hashes)
- SQLite in development, PostgreSQL on Supabase in production
  (`dj-database-url`, `psycopg`)
- WhiteNoise for static files, Gunicorn as a local production-style server
- Vercel Blob for uploaded images (`stagger/storage.py`), Pillow for image fields

Every package and its exact version is listed in `requirements.txt`.

## Run it locally

From a clean clone:

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Then open http://127.0.0.1:8000/.

- `.env.example` is ready for local work as it is: debug mode on, a SQLite
  file next to `manage.py`, uploads saved under `media/`.
- `manage.py` reads the `.env` file, so the values in it apply to every
  `manage.py` command. `.env` is git-ignored.
- `migrate` creates the tables. `seed_demo` fills the shop with demo data
  (see below). It can be run again safely: it never makes a second copy of
  anything.

## Demo data

`seed_demo` fills an empty shop with enough to show every feature:

- **Catalogue**: 10 categories, 4 brands (Stagger and three made-up makers:
  Varnel, Loomwick, Ferrow) and 21 products in five colours (white, grey,
  black, blue, clear), two layouts and two switch types, so the brand, colour,
  layout and switch filters all narrow the list.
- **Pictures**: every product gets a main picture, and the keyboards and a
  few accessories a gallery. They are the shop's own line drawings, made from
  `static/js/iso.js` by `catalog/demo_images/make_images.cjs` (Node and
  Google Chrome) and stored as PNG files in `catalog/demo_images/`.
  `seed_demo` uploads them through the default storage: `media/` on a laptop,
  Vercel Blob on the live site.
- **Activity over the last month**: 11 orders (pending, shipped, delivered
  and one cancelled) placed through the real checkout, 12 ratings with short
  reviews, about 20 searches, product views on most days and a few
  wishlists. The dates are spread out, so the charts of
  `/dashboard/admin/` have a shape.

What already exists is kept: a product that has a picture keeps it, an order
is found again by its `DEMO-n` payment reference, and a demo customer's own
cart is left as it was.

## Demo logins

`seed_demo` creates one account per role, plus four extra customers whose
orders, ratings and views feed the statistics and the suggestions:

| Username | Role | What it can open |
|---|---|---|
| `user_demo` | `user` | the shop, cart, orders, own dashboard and profile |
| `customer2` … `customer5` | `user` | the same as `user_demo` |
| `staff_demo` | `privileged` | the same, plus the catalogue pages under `/manage/` |
| `admin_demo` | `admin` | everything, including user roles and `/dashboard/admin/` |

All of them share one password: the constant `DEMO_PASSWORD` at the top of
`catalog/management/commands/seed_demo.py`. The password is set only when an
account is first created, so running `seed_demo` again does not reset a
password that was changed later.

## Architecture

The project package `stagger/` holds what belongs to the whole site: the
settings, the root URL table, the WSGI entry point, the Blob storage class,
the admin site and the Content-Security-Policy middleware. Each area of the
shop is one Django app:

| App | What it owns |
|---|---|
| `accounts` | The user model with its `role` field (`user`, `privileged`, `admin`); registration, login, profile, password change, the personal dashboard |
| `catalog` | Categories, brands, products and their images; the home page, product list, search and filters, product page; the `seed_demo` command |
| `engagement` | Ratings and reviews, the wishlist, and the logs of product views and searches |
| `orders` | The cart, checkout, orders and order history |
| `backoffice` | The site's own management pages under `/manage/`: products, categories, brands, user roles |
| `recommender` | Product suggestions shown on other apps' pages; it has no pages or tables of its own |
| `analytics` | The administrator's statistics page and its JSON endpoint under `/dashboard/admin/` |

`templates/` holds the templates of every app (`base.html` has the blocks
`title`, `description`, `styles`, `content` and `scripts`); `static/` holds
the CSS, JavaScript and images.

### Who may do what

Access follows the `role` field of the account, not Django's `is_staff` and
`is_superuser` flags. `privileged` and `admin` may add and edit products,
categories and brands; only `admin` may delete them, manage user accounts
and see the statistics.

Django's built-in admin at `/admin/` is kept as an extra tool. It asks for
both `is_staff` and the role `admin` (`stagger/admin.py`). An account made
with `createsuperuser` has the role `user`, so it cannot enter until an
administrator gives it the role `admin` on `/manage/users/`. The demo
accounts do not have `is_staff` and cannot enter either.

## How Bootstrap is used

Bootstrap 5.3.8 is the base of the front end: its CSS and its JavaScript
bundle load in `templates/base.html` from a pinned CDN build with integrity
hashes. The site's own look (`static/css/site.css`, `home.css`) is a theme on
top of it, set mostly through Bootstrap's CSS variables, so Bootstrap's
parts take the site's greys, its one blue and its rounded corners.

**Grid** (`.row`, `.col-*`, gutters, `order-*`):

| Page | Layout |
|---|---|
| Cart, checkout | `.row` with `.col-lg` (lines or form) and `.col-lg-auto` (summary); on checkout `.order-lg-last` puts the summary, read first, on the right |
| Profile, settings, password | `.row` with `.col-md` (form) and `.col-md-auto` `.order-md-first` (account card on the left) |
| Dashboard | `.row .row-cols-1 .row-cols-md-2`, panels `.h-100` |
| Log in, register | `.row .gx-md-5`, `.col-md-auto` (form) and `.col-md` (drawing) |
| Statistics | filters in `.row .g-3` with `.col-md`; each chart and its table in `.col-lg-7` and `.col-lg-5`; the last three lists in `.row-cols-1 .row-cols-md-2 .row-cols-lg-3` |

**Components:**

- **Navbar**: the menu bar is a `.navbar .navbar-expand` with `.navbar-brand`,
  `.navbar-nav` and `.nav-link`. It has no `.collapse`: on a 375px phone every
  item (links, cart, speaker, picture) already fits, and a menu button would
  hide them behind an extra tap.
- **Dropdown** (Bootstrap's JavaScript): the account menu under the profile
  picture uses `data-bs-toggle="dropdown"`, `.dropdown-menu`, `.dropdown-item`
  and `.dropdown-divider`. Bootstrap opens and closes it, sets `aria-expanded`,
  moves through the items with the arrow keys and closes it on Escape, on a
  click outside or when Tab leaves it.
- **Buttons**: `.btn .btn-primary` for the main action of a page,
  `.btn .btn-outline-secondary` for quieter ones. (The shop and manage pages
  still use the site's own `.button` classes, drawn the same.)
- **Forms**: `templates/_form_fields.html` prints every field with
  `.form-label`, `.form-control` or `.form-select`, `.form-text` for help and,
  on a wrong field, `.is-invalid` with its errors in `.invalid-feedback`. The
  filters in `accounts/templatetags/bootstrap_forms.py` add the classes
  through Django's own `label_tag()` and `as_widget()`, so `aria-invalid` and
  `aria-describedby` stay.
- **Alerts**: the one-off notices are `.alert` with `.alert-success`,
  `.alert-danger`, `.alert-warning` or `.alert-info` by the message's level;
  a form's whole-form error is an `.alert-danger`.
- **Utilities**: `.visually-hidden`, `.visually-hidden-focusable` (the skip
  link), `.h-100`, `.d-block`, `.align-items-*`.

**Theme** (in `site.css`): `--bs-body-*`, `--bs-border-color`,
`--bs-border-radius` and the form colours on `:root`; `--bs-btn-*` on `.btn`,
`.btn-primary` and `.btn-outline-secondary`; `--bs-navbar-*` and
`--bs-nav-link-*` on the menu bar; `--bs-dropdown-*` on the account menu;
`--bs-alert-*` on the notices; `--bs-gutter-x` and `--bs-gutter-y` where a
layout needs a gap that Bootstrap's spacing scale lacks. The few places where
Bootstrap writes a value directly (the blue glow around a focused field or
link) are overridden with the site's dark focus ring. Everything works under
the strict Content-Security-Policy: no inline styles or scripts, and the
dropdown uses `data-bs-display="static"`, so its place comes from the
stylesheet.

Before and after screenshots of the main pages, at 1280px and 375px, are in
`docs/screenshots/bootstrap/`.

## How the recommender ranks products

The code and a worked example are in `recommender/services.py`. In short,
every product that can be bought gets three numbers:

| Signal | Weight | What it measures |
|---|---|---|
| co-view | 3 | how many other shoppers who viewed something you viewed also viewed this product (only for products you have not viewed yet) |
| affinity | 2 | how well it fits your taste, 0 to 4: one point each for sharing a switch type, a layout or a brand with a product you rated 4 or 5 stars, and one point when its name or brand contains one of your last five searches |
| popularity | 1 | how many times its page was viewed, by anybody |

The three numbers are on different scales, so each is divided by the highest
value it has among the candidates, which makes it a number from 0 to 1. Then:

```
score = 3 * co-view + 2 * affinity + 1 * popularity
```

The best possible score is 6. Products are shown from the highest score
down. Inactive products, products out of stock, products you already bought
and the product you are looking at are never suggested. A visitor who is not
logged in has no history, so for them the ranking is simply by popularity.

## Settings

All configuration comes from environment variables. Nothing secret is in the
code.

| Variable | Meaning | Default |
|---|---|---|
| `SECRET_KEY` | Django's signing key (sessions, CSRF tokens) | none; required unless `DEBUG=True` |
| `DEBUG` | `True` turns on debug mode; any other value leaves it off | off |
| `ALLOWED_HOSTS` | Comma-separated host names the site answers to | empty |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated origins allowed to post forms, with `https://` | empty |
| `DATABASE_URL` | Database address | see below |
| `POSTGRES_URL_NON_POOLING` | Database address set by Supabase; used when `DATABASE_URL` is empty | none |
| `BLOB_READ_WRITE_TOKEN` | Vercel Blob token for uploaded images | empty: uploads go to `media/` |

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

## Security settings

When `DEBUG` is off, the settings turn on the HTTPS redirect, secure cookies
and HSTS. `X_FRAME_OPTIONS = "DENY"` and the no-sniff header are always on.

Five wrong passwords for one username lock that username's login (site and
`/admin/`) for 15 minutes; the limits are in `accounts/lockout.py`.

Every page is sent with a Content-Security-Policy header
(`stagger/middleware.py`). It tells the browser what a page may load:

| Directive | Allowed | Why |
|---|---|---|
| `default-src` | this site | the rule for anything not named below, such as `fetch()` calls |
| `script-src` | this site, `cdn.jsdelivr.net` | our own scripts, Bootstrap and Chart.js; a script written inside a page never runs |
| `style-src` | this site, `cdn.jsdelivr.net`, one hash | our own CSS and Bootstrap; the hash allows the `<style>` block of `500.html` only |
| `img-src` | this site, `data:`, `*.public.blob.vercel-storage.com` | our images, the small pictures inside Bootstrap's CSS, uploaded images |
| `object-src` | nothing | no plugins |
| `base-uri`, `form-action` | this site | links and forms cannot be pointed somewhere else |
| `frame-ancestors` | nothing | the pages cannot be shown inside a frame |

Three things to know when changing templates:

- An inline `<script>`, an `onclick="..."` attribute, an inline `<style>` or
  a `style="..."` attribute is blocked. Put the code in a file under
  `static/`.
- A file from a new outside host is blocked until that host is added to the
  policy.
- With `DEBUG=True`, Django's own debug pages for 404 and 500 are sent
  without the header, because they are built from inline styles and scripts.
  Static files are also sent without it; they are fixed files of our own.

## Tests

```bash
python manage.py test
```

At the time of writing this runs 344 tests and all of them pass; none is
marked as an expected failure. The weaknesses found by the security review
were each written as a test first and are now fixed. The security tests are
in the files named `test_security*.py`.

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
saves files under `media/` as usual. Because the files live in the Blob
store and not on the host, they are still there after a new deployment.

Two limits to keep in mind:

- A request to the host may be at most 4.5 MB. The upload forms accept
  images up to 4 MB, and `BlobStorage` refuses anything larger itself, so
  code that saves a file without a form cannot go past the limit.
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

With `DEBUG` off, the static storage is WhiteNoise's
`CompressedManifestStaticFilesStorage`. `collectstatic` gives each file a name
with a hash of its content (`css/home.css` becomes `css/home.81921f7ba8ca.css`)
and writes the list of names to `staticfiles/staticfiles.json`. `{% static %}`
looks names up in that list, so a changed file gets a new address and a
browser can never keep an old copy. Vercel's Django build looks for this exact
storage name: it runs `collectstatic`, puts the files on its file servers, and
copies `staticfiles.json` into the app so `{% static %}` can read it. No build
command is needed in `vercel.json`.

With `DEBUG` on (development, and `manage.py test` with the `.env` from
`.env.example`), names stay plain and no `collectstatic` run is needed. To
try the hashed names locally, run `collectstatic` with `DEBUG=False` first.

JavaScript files must not write `/static/...` addresses themselves, because
those would miss the hash: pass them from the template with `{% static %}`.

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

Do not use a wildcard such as `.vercel.app` or `https://*.vercel.app`: every
site hosted on Vercel, including somebody else's, would then count as trusted.

`DEBUG` is left unset, so it is off.

A changed variable applies only to new deployments: redeploy after editing one.

### Migrations and demo data

Migrations are not run on request or during the build. Run them from your own
machine against the production database. Copy the value of
`POSTGRES_URL_NON_POOLING` from the Vercel project (Settings, Environment
Variables) and pass it as `DATABASE_URL`:

```bash
DATABASE_URL="<value of POSTGRES_URL_NON_POOLING>" python manage.py migrate
```

```bash
DATABASE_URL="<value of POSTGRES_URL_NON_POOLING>" BLOB_READ_WRITE_TOKEN="<value of BLOB_READ_WRITE_TOKEN>" python manage.py seed_demo
```

Run `migrate` after every deployment that adds a migration. `seed_demo` is
needed once, to fill the shop and create the demo accounts; running it again
changes nothing that already exists. Pass the Blob token too (same place in
the Vercel project): without it the product pictures would be written to
your own `media/` folder instead of the Blob store, and the live site could
not show them.

On a database seeded by an older version of `seed_demo`, running it again
adds what is new (brands, pictures, customers, activity) and gives products
still at the old "white, Stagger" values their real brand and colour.
Products edited since are left as they are.

Use the non-pooling address, not `POSTGRES_URL`: `migrate` needs one database
session from start to end, which the pooled address does not give. The address
contains the database password, so never commit it or paste it anywhere.

The demo accounts on the live site have the password written in the
repository. Change it there (log in, Profile, change password) if the site
is to stay public.

### Checking a new deployment

1. Open `https://<host>/`: the home page loads over HTTPS and its CSS is
   applied (static files work).
2. Run the `migrate` command above: it ends without an error (the database is
   reachable).
3. Log in as `staff_demo`, add an image to a product on `/manage/`, redeploy
   and open the product again: the image is still there (uploads are in the
   Blob store).

The results of these checks are recorded in
[docs/report-notes.md](docs/report-notes.md).
