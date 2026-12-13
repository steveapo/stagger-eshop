# Stagger

A Django shop for mechanical keyboards, keycaps, switches and accessories.
Built as the final project for ITC4214 Internet Programming.

**Live:** https://stagger-eshop.vercel.app

## Features

- Catalogue with categories, sub-categories, search and filters (price, brand, colour, layout, switch)
- Accounts with three roles: customer, staff, administrator
- Cart, simulated checkout and order history
- Ratings, reviews and a wishlist, saved without reloading the page
- Product suggestions from views, ratings and searches
- Management pages for staff under `/manage/`
- Analytics dashboard for administrators at `/dashboard/admin/`

## Stack

Python 3.13, Django 5.2, Bootstrap 5, Chart.js. SQLite locally, PostgreSQL (Supabase) and Vercel Blob in production.

## Run locally

```bash
python3.13 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

`seed_demo` adds demo products, orders and the accounts `user_demo`, `staff_demo` and `admin_demo`. Their password is `DEMO_PASSWORD` in `catalog/management/commands/seed_demo.py`.

## Tests

```bash
python manage.py test
```

## Configuration

Settings come from environment variables; see [.env.example](.env.example). With `DEBUG` off the site needs `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` and a database address (`DATABASE_URL` or `POSTGRES_URL_NON_POOLING`). `BLOB_READ_WRITE_TOKEN` sends uploads to Vercel Blob.

More detail: [docs/SRS.md](docs/SRS.md) (specification) and [docs/report-notes.md](docs/report-notes.md) (deployment and audit notes).
