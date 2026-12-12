# Report notes

Measurements and check results to quote in the project report. The first
part was recorded locally on the branch `foundation/hardening-docs`.
"Recorded 7 December 2026" has the deployment check, the production checks
and the test map. The last part, "Recorded 12 December 2026", is the
latest: Lighthouse on the final site, the deployment check and the test
count. Where an older number and a newer one differ, quote the newer one.

## Recorded locally (26 November 2026)

### Django's deployment check

Command, with production-like values (the secret is a throwaway, the
database address is only there because the settings refuse to start
without one; the check opens no connection):

```bash
DEBUG=False SECRET_KEY=<50 random characters> ALLOWED_HOSTS=stagger-eshop.vercel.app CSRF_TRUSTED_ORIGINS=https://stagger-eshop.vercel.app DATABASE_URL=sqlite:///db.sqlite3 python manage.py check --deploy
```

Output:

```
System check identified no issues (0 silenced).
```

Nothing had to be changed in `stagger/settings.py`: the HTTPS redirect,
secure cookies, HSTS, the no-sniff header and `X_FRAME_OPTIONS` were already
set for `DEBUG` off.

### Tests

```bash
python manage.py test
```

```
Found 344 test(s).
Ran 344 tests
OK
```

No test is marked as an expected failure any more. The security review
first wrote each weakness it found as a failing test; these five now pass:

| Test file | Weakness that is now refused |
|---|---|
| `backoffice/tests/test_security.py` | an image with extra bytes after the picture |
| `stagger/tests/test_security_input.py` | a null byte in the search text |
| `stagger/tests/test_security_input.py` | a review holding a null byte |
| `stagger/tests/test_security_input.py` | deeply nested JSON (answers 400, not 500) |
| `analytics/tests/test_security.py` | a date at the edge of the calendar on the statistics page |

Also fixed, and no longer expected failures:

| Weakness | Fix |
|---|---|
| A superuser with the role `user` could enter `/admin/` | `stagger/admin.py`: the admin site also asks for the role `admin` |
| No Content-Security-Policy header | `stagger/middleware.py` |
| The 4 MB upload limit lived in the forms only | `BlobStorage._save` refuses larger files itself |
| No limit on login attempts | `accounts/lockout.py`: login lockout, described below |

### Login lockout

Failed logins are counted per typed username (letter case ignored) in the
`LoginAttempt` table. After 5 failures, each within 15 minutes of the one
before, that username is refused for 15 minutes, even with the correct
password. A correct login deletes the count. Names with no account are
counted the same way and get the same message, so the page does not show
which accounts exist. The two limits are `MAX_FAILED_LOGINS` and
`LOCKOUT_TIME` in `accounts/lockout.py`, and the same form check runs on
`/accounts/login/` and on `/admin/login/`. Known trade-off: anybody who
knows a username can lock its owner out for 15 minutes by sending wrong
passwords on purpose. The count is per username, not per IP address, so it
does not stop one guess each against many usernames, and rows for made-up
names stay in the table until they are deleted.

### Content-Security-Policy

The header sent with every page:

```
Content-Security-Policy: default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; style-src 'self' https://cdn.jsdelivr.net 'sha256-k6fdRUBLPtr58AxG/76mUYvbTEfTU4nHqbePxR+jFvM='; img-src 'self' data: https://*.public.blob.vercel-storage.com; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'
```

The `sha256-...` value is the hash of the `<style>` block in
`templates/500.html`. It is worked out from the file when the site starts,
so it changes by itself if that block is edited.

Checked in a browser on the local site (`runserver`, logged in as
`admin_demo`), with the console open: the home page, the product list, a
product page (including adding to the wishlist, which uses `fetch()`), the
cart, the personal dashboard, `/manage/`, the "add a product" form, the
statistics page (both charts with data were drawn) and the login page of
`/admin/`. The console showed no policy violation on any of them.

Not checked locally: the 500 page under the policy (with `DEBUG=True` Django
shows its own debug page instead), and an image served from the Blob store
(local uploads go to `media/`). Both are in the list below.

## Lighthouse scores (30 November 2026)

| Page | Performance | Accessibility | Best Practices | SEO |
|---|---|---|---|---|
| Home `/`, mobile | 94 | 100 | 100 | 100 |
| Home `/`, desktop | 99 | 100 | 100 | 100 |
| Shop `/products/`, mobile | 97 | 100 | 100 | 100 |
| Shop `/products/`, desktop | 100 | 100 | 100 | 100 |

Measured with Lighthouse CLI 13.6.0 against https://stagger-eshop.vercel.app
after PR 40 was deployed (mobile is the default settings, desktop is
`--preset=desktop`). The first run found a missing favicon (Best Practices
96) and a layout shift on the desktop shop page (Performance 91); both were
fixed in PR 40.

## Recorded 7 December 2026

Everything below was measured against `main` at `b37489b` (PR 76) and the
live site as deployed from it. The live checks used only public requests
with no login.

### Lighthouse on the live site

Lighthouse CLI 13.7.0, headless Chrome, against
https://stagger-eshop.vercel.app on 7 December 2026. Mobile is the default
settings (throttled phone), desktop is `--preset=desktop`. One run per page
and setting unless noted.

| Page | Setting | Performance | Accessibility | Best Practices | SEO |
|---|---|---|---|---|---|
| Home `/` | mobile | 97 | 100 | 100 | 100 |
| Home `/` | desktop | 99 | 100 | 100 | 100 |
| Shop `/products/` | mobile | 97 | 100 | 100 | 100 |
| Shop `/products/` | desktop | 98 | 100 | 100 | 100 |
| Product `/products/field-60/` | mobile | 83 (second run: 92) | 100 | 100 | 100 |
| Product `/products/field-60/` | desktop | 95 | 100 | 100 | 100 |
| Login `/accounts/login/` | mobile | 99 | 100 | 100 | 63 |
| Login `/accounts/login/` | desktop | 100 | 100 | 100 | 66 |
| Category `/category/keyboards/` | mobile | 90 | 100 | 100 | 100 |
| Category `/category/keyboards/` | desktop | 98 | 100 | 100 | 100 |

The site has no FAQ or other text-only page, so the category page stands in
as the fifth public page. The first mobile run of the category page stopped
with a Lighthouse trace error (`NO_NAVSTART`, no scores); the row above is
the re-run.

Audits that failed in a category under 90:

- Product, mobile, Performance 83: Largest Contentful Paint 4.2 s (score 0.44).
- Product, mobile, Performance 83: Speed Index 4.2 s (score 0.78).
- Login, mobile and desktop, SEO 63 and 66: "Page is blocked from indexing".

Why:

- Product page: the largest element is the product picture, a PNG served
  from the Blob store. Lighthouse splits its time into about 2.0 s of
  "resource load delay" and 0.3 s of download, and notes the `<img>` has no
  `fetchpriority="high"`. A second mobile run gave 92 (LCP 2.9 s), so the
  number moves with network timing.
- Login page: `robots.txt` has `Disallow: /accounts/` on purpose, so that
  personal pages stay out of search engines. The page has no `noindex` meta
  tag or header; the robots file alone causes the audit to fail. This is the
  intended behaviour, not a fault.

The "Browser errors were logged to the console" audit passed on all ten
runs, so no Content-Security-Policy violation was reported on these public
pages.

### Django's deployment check

Settings read from the environment (see the top of `stagger/settings.py`):
`SECRET_KEY` (required when `DEBUG` is off), `DEBUG`, `ALLOWED_HOSTS`,
`CSRF_TRUSTED_ORIGINS`, and `DATABASE_URL` (required when `DEBUG` is off).
`BLOB_READ_WRITE_TOKEN` is optional and only picks the upload storage.

```bash
DEBUG=False SECRET_KEY=<60 random characters, thrown away> DATABASE_URL=sqlite:///<scratch file> ALLOWED_HOSTS=stagger-eshop.vercel.app CSRF_TRUSTED_ORIGINS=https://stagger-eshop.vercel.app python manage.py check --deploy
```

```
System check identified no issues (0 silenced).
```

No warnings, so nothing needs explaining. The screenshot of this output for
the report still has to be taken.

### Production checks

All with public requests (`curl` or a browser), no login.

| Check | How | Result |
|---|---|---|
| HTTPS | `curl -sI https://stagger-eshop.vercel.app/` | Pass: `HTTP/2 200` over a valid certificate |
| Redirect to HTTPS | `curl -sI http://stagger-eshop.vercel.app/` | Pass: `308 Permanent Redirect`, `Location: https://stagger-eshop.vercel.app/` (done by Vercel before the request reaches Django; `SECURE_SSL_REDIRECT` is also on) |
| HSTS header | Same `curl -sI` on the https address | Pass: `strict-transport-security: max-age=31536000; includeSubDomains; preload` |
| Other security headers | Same command | Pass: `x-frame-options: DENY`, `x-content-type-options: nosniff`, `referrer-policy: same-origin`, `cross-origin-opener-policy: same-origin` |
| Policy header | Same command | Pass: `content-security-policy` is present and identical to the one recorded on 26 November |
| No policy violations | Lighthouse "errors in console" audit on the five public pages above | Pass on all ten runs. Pages behind a login were not checked |
| 404 page | `curl https://stagger-eshop.vercel.app/no-such-page/` | Pass: status 404, title "Page not found \| Stagger" (`templates/404.html`) |
| DEBUG off | The same 404 response | Pass: no Django debug page (no "Using the URLconf", no traceback in the body) |
| Login redirect, member pages | `curl -s -o /dev/null -w "%{http_code} %{redirect_url}"` on each address, logged out | Pass: `/accounts/profile/`, `/dashboard/`, `/orders/` and `/checkout/` all answer 302 to `/accounts/login/?next=<the page>` |
| Staff areas, logged out | Same, on `/manage/` and `/dashboard/admin/` | Pass: both 302 to `/accounts/login/?next=...`; no staff page is shown |
| Django admin, logged out | Same, on `/admin/` | Pass: 302 to `/admin/login/?next=/admin/` |
| Static files hashed | Links in the home page's HTML | Pass: e.g. `/static/css/site.cea3547d2bd2.css`, `/static/js/clack.9d9479422bd3.js`, `/static/img/favicon.7e1722463884.svg` |
| Product images from Blob | `<img>` addresses on `/products/field-60/`, then `curl -sI` on one | Pass: `https://icnoxml1c03jgiwz.public.blob.vercel-storage.com/products/...png`, `200`, `content-type: image/png` |
| robots.txt | `curl https://stagger-eshop.vercel.app/robots.txt` | Pass: 200; disallows `/manage/`, `/dashboard/`, `/admin/`, `/accounts/`, `/cart/`, `/checkout/`, `/orders/`; allows the rest |
| Demo data, categories | Category links on `/products/` | Pass: 3 (Accessories, Keyboards, Keycaps) |
| Demo data, products | Product links on `/products/` pages 1 and 2 (page 3 is 404) | Pass: 21 products; per category 8 + 2 + 11 = 21 |

Seen in passing: hashed static files are served by Vercel's CDN with
`cache-control: public, max-age=0, must-revalidate` (plus an `etag`), not
the ten-year `immutable` header that the comment in `stagger/settings.py`
describes for WhiteNoise. Files are revalidated rather than re-downloaded,
so nothing is broken, but the comment does not match what the live site
sends.

Not checked here, because each needs a login or a change on the live site:
the 403 page for `user_demo` on `/manage/`, the Django admin refusing
`admin_demo`, the redirect back after a real login, an image upload
surviving a redeploy, and policy violations on pages behind a login.

### Checked from the code, not on the live site

| Item | Where |
|---|---|
| Custom 500 page | `templates/500.html` (its own inline `<style>`, allowed by the hash in the policy). Django uses it by name when `DEBUG` is off. Tested by `stagger/tests/test_errors.py`, `ErrorPageTests.test_500_page_is_custom`, which raises a deliberate error with `DEBUG` off |
| Custom 403 page | `templates/403.html`; `accounts/mixins.py` raises `PermissionDenied` for a logged-in user with the wrong role |
| Secrets in environment variables | `stagger/settings.py`: `SECRET_KEY`, `DATABASE_URL`, `BLOB_READ_WRITE_TOKEN` are read from the environment; the site refuses to start without `SECRET_KEY` and `DATABASE_URL` when `DEBUG` is off |
| `DEBUG` off by default | `stagger/settings.py`: only the exact value `True` turns it on |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | `stagger/settings.py`, comma-separated lists from the environment |
| HTTPS settings | `stagger/settings.py`, when `DEBUG` is off: `SECURE_SSL_REDIRECT`, `SECURE_PROXY_SSL_HEADER`, secure session and CSRF cookies, HSTS for one year with subdomains and preload |
| Redirects after login and logout | `stagger/settings.py`: `LOGIN_URL = "login"`, `LOGIN_REDIRECT_URL = "dashboard"`, `LOGOUT_REDIRECT_URL = "home"`. Tested by `accounts/tests/test_auth.py`, `LoginLogoutTests` |
| Demo accounts | `catalog/management/commands/seed_demo.py`, `DEMO_USERS`: `admin_demo` (role `admin`), `staff_demo` (role `privileged`), `user_demo` (role `user`), plus `customer2` to `customer5`. All share the demo password set in that file. Run with `python manage.py seed_demo`; tested by `catalog/tests/test_seed.py` |

### Tests

```bash
DEBUG=True python manage.py test
```

```
Found 457 test(s).
System check identified no issues (0 silenced).
Ran 457 tests in 60.068s
OK
```

Test map. The numbers are the `test_` methods in each file; they add up to
457.

| Feature in the brief | Test files (classes) | Tests |
|---|---|---|
| Catalogue | `catalog/tests/test_models.py` (CategoryTests, ProductTests), `test_home.py` (HomePageTests), `test_nav_reviews.py` (CategoryMenuTests, CategorySceneTests, ReviewListTests, LiveReviewTests), `stagger/tests/test_urls.py` | 6 + 7 + 20 + 1 = 34 |
| Search and filters | `catalog/tests/test_search_filters.py` (ApplyFiltersTests, ProductListPageTests); the rating filter (RatingFilterTests) is counted in the ratings row | 17 |
| Registration and validation | `accounts/tests/test_auth.py` (RegistrationTests, LoginLogoutTests, ProfileTests, PasswordChangeTests), `accounts/tests/test_models.py`, `stagger/tests/test_form_feedback.py` | 23 + 5 + 4 = 32 |
| Profile and dashboard | `accounts/tests/test_dashboard.py`, `test_settings.py`, `test_nav.py`, `test_security_uploads.py` (avatar uploads) | 6 + 4 + 7 + 5 = 22 |
| In-site admin (`/manage/`) | `backoffice/tests/test_crud.py` (ProductCrudTests, CategoryAndBrandTests, UserManagementTests), `test_reviews.py` (ReviewModerationTests), `test_security.py` (ImageCheckTests, ProductUploadTests) | 33 + 8 + 12 = 53 |
| Role security | `accounts/tests/test_roles.py` (RoleMixinTests), `backoffice/tests/test_permissions.py`, `analytics/tests/test_security.py`, `stagger/tests/test_security_permissions.py` (PermissionMatrixTests, DjangoAdminGateTests), `accounts/tests/test_security.py` (PrivilegeEscalationTests, DjangoFlagsTests, SessionTests), `accounts/tests/test_lockout.py` | 8 + 6 + 3 + 5 + 15 + 12 = 49 |
| Application security: XSS, CSRF, own data only | `stagger/tests/test_security_input.py` (escaped search, filter, review and form text, open redirects), `test_security_csrf.py` (CsrfTests, CsrfConfigurationTests), `orders/tests/test_ownership.py`, `orders/tests/test_security.py`, `engagement/tests/test_security.py` (EngagementOwnershipTests), `stagger/tests/test_security_storage.py`, `test_storage.py` | 24 + 6 + 5 + 9 + 6 + 4 + 3 = 57 |
| Ratings (async) | `engagement/tests/test_ratings.py` (RatingTests, WishlistTests, ProductPageTests, RatingFilterTests; posts JSON as the page's `fetch()` does), `test_models.py`, `test_migrations.py` (half-star migration) | 17 + 9 + 1 = 27 |
| Recommender | `recommender/tests/test_recommend.py` (RecommendTests, RecommendationStripTests) | 18 |
| Cart and orders | `orders/tests/test_cart.py`, `test_checkout.py`, `test_models.py`, `test_phone_flags.py`, `test_tracking.py` | 14 + 31 + 5 + 12 + 11 = 73 |
| Analytics: ORM aggregation, JSON endpoint, filters | `analytics/tests/test_queries.py` (QueryTests), `test_api.py` (StatsApiTests), `engagement/tests/test_logging.py` (view and search logging, popular sort) | 14 + 9 + 8 = 31 |
| Deployment settings | `stagger/tests/test_security_settings.py` (ProductionSettingsTests, ResponseHeaderTests), `test_settings.py` (SettingsFromEnvTests, DatabaseFromEnvTests), `test_static_files.py`, `test_errors.py` (403, 404, 500 pages) | 20 + 8 + 3 + 5 = 36 |
| Demo data | `catalog/tests/test_seed.py` (SeedDemoTests) | 8 |


## Recorded 12 December 2026

Measured against `main` at `c278d4f` (PR 89, the last feature change) and
the live site as deployed from it.

### Lighthouse on the live site

Lighthouse CLI 13.8.0, headless Chrome, against
https://stagger-eshop.vercel.app on 12 December 2026. Mobile is the default
settings (throttled phone), desktop is `--preset=desktop`. Same five public
pages as on 7 December. Mobile Performance moves a lot between runs, so the
three mobile pages that scored under 90 on the first run were run a second
time; both runs are shown.

| Page | Setting | Performance | Accessibility | Best Practices | SEO |
|---|---|---|---|---|---|
| Home `/` | mobile | 78 (second run: 97) | 100 | 100 | 100 |
| Home `/` | desktop | 99 | 100 | 100 | 100 |
| Shop `/products/` | mobile | 94 | 100 | 100 | 100 |
| Shop `/products/` | desktop | 99 | 100 | 100 | 100 |
| Product `/products/field-60/` | mobile | 79 (second run: 90) | 100 | 100 | 100 |
| Product `/products/field-60/` | desktop | 95 | 100 | 100 | 100 |
| Login `/accounts/login/` | mobile | 99 | 100 | 100 | 63 |
| Login `/accounts/login/` | desktop | 100 | 100 | 100 | 66 |
| Category `/category/keyboards/` | mobile | 84 (second run: 79) | 100 | 100 | 100 |
| Category `/category/keyboards/` | desktop | 99 | 100 | 100 | 100 |

Accessibility and Best Practices are 100 on every page and setting. SEO is
100 everywhere except the login page.

Audits that failed in a category under 90:

- Home, mobile, first run: Total Blocking Time 470 ms and Speed Index
  4.9 s. The second run scored 97.
- Product, mobile, first run: Largest Contentful Paint 4.2 s, the product
  picture served from the Blob store (the same cause as on 7 December).
  The second run scored 90.
- Category, mobile, both runs: Largest Contentful Paint about 3.1 s and
  Total Blocking Time 340 to 530 ms. The page draws one picture per product
  in the browser, which costs main-thread time on a throttled phone.
- Login, mobile and desktop: "Page is blocked from indexing". `robots.txt`
  has `Disallow: /accounts/` on purpose, so personal pages stay out of
  search engines.

The "Browser errors were logged to the console" audit passed on all runs,
so no Content-Security-Policy violation was reported on these pages.

### Django's deployment check

Same command and settings as on 7 December, on `c278d4f`:

```
System check identified no issues (0 silenced).
```

### Tests

```bash
DEBUG=True python manage.py test --parallel 4
```

```
Ran 503 tests
OK
```

The same 503 tests also pass from the source ZIP unpacked into an empty
folder with `.env.example` copied to `.env`.
