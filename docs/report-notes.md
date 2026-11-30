# Report notes

Measurements and check results to quote in the project report. The first
part was recorded locally on the branch `foundation/hardening-docs`. The
second part can only be measured on the live site and is still empty.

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

## To fill in after the production deploy

Everything in this part is a placeholder. Nothing below has been measured.

### Production checks

| Check | How | Result |
|---|---|---|
| HTTPS | Open `https://stagger-eshop.vercel.app/`; the browser shows a valid certificate | _to fill in after the production deploy_ |
| Redirect to HTTPS | Open `http://stagger-eshop.vercel.app/`; the address changes to `https://` | _to fill in after the production deploy_ |
| HSTS header | `curl -sI https://stagger-eshop.vercel.app/` shows `Strict-Transport-Security` | _to fill in after the production deploy_ |
| Policy header | The same command shows `Content-Security-Policy` | _to fill in after the production deploy_ |
| No policy violations | Open the pages listed above with the console open | _to fill in after the production deploy_ |
| 404 page | Open `/no-such-page/`; our own page appears, with no debug details | _to fill in after the production deploy_ |
| 403 page | Log in as `user_demo` and open `/manage/`; our own page appears | _to fill in after the production deploy_ |
| 500 page | If one can be caused safely: our own page appears, styled | _to fill in after the production deploy_ |
| Login redirects | Open `/dashboard/` logged out; the login page appears and returns to the dashboard after login | _to fill in after the production deploy_ |
| Django admin gate | Log in as `admin_demo` and open `/admin/`; the admin login page appears, not the admin | _to fill in after the production deploy_ |
| Uploaded image survives a redeploy | Add an image to a product on `/manage/`, redeploy, open the product again | _to fill in after the production deploy_ |
| Uploaded image is shown | The same image loads from `*.public.blob.vercel-storage.com` with no policy violation | _to fill in after the production deploy_ |
