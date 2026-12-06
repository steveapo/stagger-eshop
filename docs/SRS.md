# Software Requirements Specification — Stagger (Mechanical Keyboard E-Shop)

| | |
|---|---|
| Course | ITC4162 (recoded from ITC4214 – Internet Programming, Level 6) |
| Term | Fall 2026 |
| Document status | v1.0 (updated) — lines changed to match the built system are marked "(updated)" |
| Author | (student) |

> Names, roles and attribute choices marked **[my call]** were chosen by the drafter, not decided by you. Change them freely.

---

## 1. Introduction

### 1.1 Purpose
This document specifies the requirements for **Stagger**, a Django web application for an imaginary specialty retailer of mechanical keyboards and parts. It is the baseline for design, implementation, testing, and for the "features to implement" part of the presentation.

### 1.2 The business (imaginary company)
**Stagger** is an online shop for enthusiasts building and upgrading mechanical keyboards: prebuilt boards, DIY kits, switches, keycaps and accessories. Its edge over a generic store is **deep filtering** (layout, switch feel, colour, brand) and a **visual, isometric storytelling** experience that shows how a keyboard is assembled.
*[my call: the name "Stagger" (a keyboard-layout term) is a placeholder.]*

### 1.3 Goals
- G1. Meet every mandatory feature in the brief and be verifiable in the deployed app and source code.
- G2. Present a distinctive visual identity through hand-built isometric illustrations and scroll-based interactions.
- G3. Keep all logic explainable line by line (Code Q&A requirement).
- G4. Deploy securely and publicly with demo data and accounts.

### 1.4 Non-goals
- Real payments, financial transactions, or email notifications (explicitly excluded by the brief). The checkout's card form is a simulation in test mode: nothing reaches a payment provider (see FR-ORD-2). (updated)
- AI/RAG features (dropped by decision).
- 3D engines (Three.js) or video/frame-sequence scrolling (rejected approaches).
- Multi-currency, tax, shipping carriers, inventory suppliers, a mobile app.

### 1.5 Anti-goals (failure even if it technically works)
- Isometric motion that breaks accessibility, mobile usability or Lighthouse scores.
- Any feature present in the UI but not working or not checkable in the deployed app (earns no marks).
- Code the author cannot explain.

### 1.6 Definitions
| Term | Meaning |
|---|---|
| Layout | Keyboard size: 60%, 65%, 75%, TKL, full-size |
| Switch type | Linear, tactile, clicky |
| Exploded view | Isometric illustration whose layers separate on scroll |
| Role | Administrator, Privileged User, User (plus anonymous Public) |

### 1.7 References
Project brief "L6-ITC4214 – Project" (marking scheme, deployment rules); Django 5.2 LTS documentation; Bootstrap 5; Chart.js. Every extra library goes in `requirements.txt` and on the presentation's References slide.

---

## 2. Overall Description

### 2.1 Product perspective
A server-rendered Django monolith with progressive JavaScript: Django templates and views, SQLite in development and PostgreSQL in production [my call], vanilla JS (`fetch`) for AJAX and scroll effects, Bootstrap 5 customised, Chart.js for analytics.

### 2.2 User classes and roles
| Role | Who | Can do |
|---|---|---|
| **Public** | Anonymous visitor | Browse catalogue, search, filter, view product pages, register, log in. Cannot rate, cart-checkout, or see member pages. |
| **User** | Registered customer | Everything Public can, plus profile, dashboard, wishlist, ratings/reviews, cart, checkout, own order history. |
| **Privileged User** | Staff / catalogue editor **[my call]** | Everything User can, plus in-site create/update of products and categories and review moderation. Cannot delete users, manage roles, or see analytics. |
| **Administrator** | Shop owner | Everything, plus full product/category/user CRUD, role assignment, and the analytics dashboard. |

Access is enforced **server-side on every view** (not by hiding menu items). Typing an admin URL as a non-admin must return a redirect to login (anonymous) or a 403 page (insufficient role).

### 2.3 Operating environment
Modern evergreen browsers on desktop, tablet and mobile. Python 3.12+, Django ≥ 5.2 LTS. Public HTTPS hosting (provider to be chosen — see §10).

### 2.4 Constraints (from the brief)
HTML, CSS, JS (vanilla or jQuery), a CSS framework, Django ≥ 5.2. ≥ 4 interconnected models. Own in-site admin pages (Django admin is allowed only in addition). Secrets in environment variables. At least 5 automated tests.

### 2.5 Assumptions
Illustrations are produced by the author alongside development; placeholders are used until each asset exists, so no feature is blocked on art.

---

## 3. Key Design Decisions

| # | Decision | Alternatives rejected | Why |
|---|---|---|---|
| D1 | Isometric experience = **layered SVG parts + CSS transforms driven by a scroll listener and `requestAnimationFrame` (vanilla JS)**; see §6 (updated) | Canvas frame sequence (heavy, per-product frames); Three.js / CSS 3D (needs 3D models, big library, hardest to make accessible) | Lightweight, sharp, accessible, explainable |
| D2 | Hero/exploded views for a small set of showcase pieces; **one static isometric image per product** elsewhere | Animated art for all items | Keeps a 20+ item catalogue feasible |
| D3 | Recommender is **rule-based** (co-view, co-purchase, rating affinity) computed with ORM | ML / embeddings | Explainable in the Q&A |
| D4 | Role stored on the user model, enforced by view mixins/decorators **[my call]** | Django Groups only | One obvious place to read and test |
| D5 | Product traits as **nullable columns** on `Product` (layout, switch type, colour, brand FK) **[my call]** | EAV / JSON attributes | Simple, indexable, works with ORM filters |
| D6 | Charts: server returns JSON, **Chart.js** draws | Server-rendered images | Required by the brief |

---

## 4. Functional Requirements

Priority: **M** = mandatory by brief, **S** = should (adds distinction).

### 4.1 Catalogue (M) — brief: Catalogue
- FR-CAT-1 The catalogue lists products with images, price, brand, average rating and stock status.
- FR-CAT-2 Products belong to a **category** with **sub-category** (e.g. *Keyboards → 65% Boards*; *Switches → Linear*; *Keycaps → PBT*; *Accessories → Cables*). Browsing by category and sub-category is available from navigation and breadcrumbs.
- FR-CAT-3 Each product has a detail page: gallery, description, specs, price, add-to-cart, rating widget, related items.
- FR-CAT-4 Listings are paginated.
- *Acceptance:* ≥ 3 categories and ≥ 20 products in demo data; every image has alt text.

### 4.2 Search and filtering (M)
- FR-SRCH-1 Public users search by **product name** and by **brand** (the "one other important characteristic") **[my call]**.
- FR-SRCH-2 Advanced filters, combinable: **price range**, brand, colour, layout, switch type, in-stock only, minimum rating.
- FR-SRCH-3 Sorting: price, rating, newest, popularity.
- FR-SRCH-4 Filter state lives in the URL query string (shareable, back-button safe). Filtering uses the ORM only (parameterised queries).
- FR-SRCH-5 Each search term is logged for analytics and the recommender.

### 4.3 Registration, profile, dashboard (M)
- FR-USR-1 Registration with server-side (and client-side hint) validation: unique username/email, password strength rules, matching confirmation, required fields.
- FR-USR-2 Login, logout, with correct redirects (login → intended page or dashboard; logout → home).
- FR-USR-3 Logged-in users view and edit **their own** profile (name, email, address, avatar optional, preferences). Password change.
- FR-USR-4 **Personalised dashboard** showing: recently viewed products, ratings given, orders, wishlist, and recommended items.

### 4.4 In-site administration (M)
- FR-ADM-1 Admin pages (not Django admin) to **create, update, delete** products (with multiple images), categories/sub-categories, and users.
- FR-ADM-2 Privileged Users may create/update products and categories only (see §2.2). Deleting and user management are Administrator-only.
- FR-ADM-3 Deletions require confirmation; deleting a product used in past orders must preserve order history (snapshot name and price in `OrderItem`).
- FR-ADM-4 Image upload validated for type and size.

### 4.5 Role-based security (M)
- FR-SEC-1 Four access tiers per §2.2, enforced server-side per view.
- FR-SEC-2 Menus show only links the current role may use.
- FR-SEC-3 Unauthorised access: anonymous → redirect to login with `next`; authenticated but lacking role → 403 page.

### 4.6 Application security (M)
- FR-APP-1 SQL injection: ORM only; no string-built SQL.
- FR-APP-2 XSS: template auto-escaping; no `|safe` on user content; review text sanitised.
- FR-APP-3 CSRF: tokens on every POST, including `fetch` (header `X-CSRFToken`).
- FR-APP-4 **Object-level ownership**: users can only read/change their own profile, orders, ratings, wishlist (queries filter by `request.user`; tested).

### 4.7 Ratings / reviews (M)
- FR-RAT-1 (updated) Logged-in users give a 0.5–5 star rating, in half-star steps, and optional short review per product (one per user per product; editable).
- FR-RAT-2 Submission via **`fetch`, no page reload**; UI updates average and count in place. Public users see ratings but not the form.
- FR-RAT-3 Server rejects unauthenticated or invalid submissions with JSON errors.
- FR-RAT-4 *(S)* Wishlist toggle (heart) also via `fetch`.

### 4.8 Cart and orders (M)
- FR-ORD-1 Cart for logged-in users (add, change quantity, remove, subtotal/total). Server-side persistence **[my call: DB-backed cart]**.
- FR-ORD-2 (updated) Checkout (simulated): shipping details form, order summary and a simulated card form, clearly marked as test mode; "Place order" creates an `Order` with `OrderItem`s, decrements stock, empties cart. Nothing is sent to any payment provider. Only the card brand, the last 4 digits and a `SIM-` payment reference are stored; the card number and CVC are never stored, never written back into the page after an error, and are kept out of error reports.
- FR-ORD-3 Order history and order detail pages show only the user's own orders.
- FR-ORD-4 Quantity cannot exceed stock; checkout is atomic (`transaction.atomic`).

### 4.9 Recommender (M) — see §7
- FR-REC-1 Suggest items based on the user's viewed items, searches and ratings.
- FR-REC-2 Shown on the dashboard, product pages ("Builders also viewed") and the cart. Works for new users via popularity fallback.

### 4.10 Administrator analytics dashboard (M) — see §8
- FR-ANA-1 Administrator-only page; ≥ 4 widgets (target six).
- FR-ANA-2 Statistics computed in the database with ORM aggregation (`annotate`, `Count`, `Sum`, `Avg`), never by Python loops.
- FR-ANA-3 Data served by a Django view returning JSON; charts drawn client-side with `fetch` and Chart.js.
- FR-ANA-4 Date-range and category filters.

### 4.11 Isometric experience (other advanced feature, S) — see §6
- FR-ISO-1 Home hero with scroll-driven exploded keyboard.
- FR-ISO-2 Category headers with isometric scenes.
- FR-ISO-3 Product cards/detail use a static isometric image.

### 4.12 Errors and redirects (M for deployment)
- FR-ERR-1 Custom 404 and 500 pages in the shop's style.
- FR-ERR-2 Default home page at `/`; correct redirects after login/logout and for forbidden pages.

---

## 5. Data Model

Required: ≥ 4 interconnected models. Built: 15 (updated):

```
User (AbstractUser + role, avatar, phone, address fields)
LoginAttempt (username unique, failures, last_failure)    # login lockout (updated)
Category (name, slug, parent→Category self-FK null = top level)
Brand (name, slug)
Product (name, slug, description, price, stock, brand→Brand, category→Category,
         colour, layout, switch_type, is_active, created_at, iso_image)
ProductImage (product→Product, image, alt_text, order)
ProductLayer (product→Product, image, label, z_order)      # optional: exploded-view parts
Rating (user→User, product→Product, stars, review, created_at)  # unique(user, product)
WishlistItem (user→User, product→Product)                       # unique(user, product)
Cart (user→User 1:1)                                            # (updated: 2 models)
CartItem (cart→Cart, product→Product, quantity)                 # unique(cart, product)
Order (user→User, status, total, shipping fields, card_brand, card_last4,
       payment_reference, created_at)                           # (updated)
OrderItem (order, product→Product null, name_snapshot, price_snapshot, quantity)
ProductView (user null, product, viewed_at, session_key)   # analytics + recommender
SearchLog (user null, term, created_at, result_count)      # analytics + recommender
```

Relationships: Category 1—N Product; Brand 1—N Product; Product 1—N ProductImage; User 1—N Rating/Order/Wishlist; Order 1—N OrderItem. Add DB indexes on `Product(category, price)`, `ProductView(product, viewed_at)`, `Order(created_at)`. Unique constraints enforce one rating per user per product.

---

## 6. Isometric Interaction Spec

- Assets: layered SVG (preferred) or WebP/PNG parts, same canvas size and shared isometric angle/origin so layers align. Layer order, bottom to top: case → PCB → plate → switches → keycaps.
- Behaviour: as the hero scrolls into view, layers translate along the isometric Z axis (exploded), and recombine on scroll-down. (updated) Implemented with CSS transforms driven by one passive `scroll` listener that writes a progress value (`--p`) through `requestAnimationFrame`. Deliberate deviation from the planned CSS scroll timeline with an `IntersectionObserver` fallback: scroll timelines are not available in every target browser, so one JS path was simpler to build, test and explain than two, and it also drives the per-layer sounds and step captions.
- Accessibility: wrapped in a labelled figure with a text description; **`prefers-reduced-motion`** shows the static assembled illustration with no animation; content stays readable with images off.
- Performance: only transform/opacity animated; SVG optimised; lazy-load below the fold; budget ≤ 300 KB for the hero art.
- Mobile: fewer layers and shorter scroll distance on narrow screens.
- Because art arrives progressively, each illustration slot has a placeholder so pages never break.

---

## 7. Recommender Spec

Signals: items the user viewed (`ProductView`), searches (`SearchLog`), and ratings. Scoring per candidate product (excluding already-purchased / current item):

1. **Co-view:** products viewed by other users who viewed the same items.
2. **Affinity:** same sub-category/brand/layout/switch type as items the user rated ≥ 4 or viewed repeatedly; search terms matched against names/brands.
3. **Popularity fallback** (cold start): top-rated and most-viewed overall.

Score = weighted sum of the three, computed with ORM `annotate` and `Count`; top N (e.g. 6) returned. Weights are constants documented in code so the logic can be explained and tested.

---

## 8. Administrator Analytics Spec

Widgets (all driven by `GET /dashboard/admin/api/stats/?from=&to=&category=`, JSON) (updated):
1. Total orders and revenue, plus a line chart of the last 30 days.
2. Top 10 best-selling products. (updated)
3. Top 10 highest-rated products. (updated)
4. Most viewed categories and most searched terms.
5. Products with no views or no sales.
6. New user registrations over time.

Filters: date range and category. Admin-only (mixin + test). All figures from ORM aggregation. Needs `ProductView`, `SearchLog`, `Order`, `OrderItem`, `Rating`, `User.date_joined` — all in §5.

---

## 9. Non-Functional Requirements

- **Accessibility:** semantic HTML, alt text, labelled fields, visible focus, WCAG AA colour contrast, keyboard operable, reduced-motion support.
- **Responsiveness:** desktop, tablet, mobile (Bootstrap grid + custom breakpoints).
- **Performance:** Lighthouse targets ≥ 90 (Accessibility, Best Practices, SEO) and ≥ 80 Performance on the deployed site; scores go in the report.
- **Security:** see 4.5/4.6 and §10.
- **Maintainability:** apps split by domain (`accounts`, `catalog`, `cart_orders`, `analytics`, `recommender`), docstrings and comments, README, `.env.example`, regular meaningful commits from week 1.
- **Testing:** at least 5 automated tests; planned list: (1) non-admin blocked from admin pages; (2) user cannot read another user's order; (3) rating endpoint rejects anonymous POST; (4) checkout creates `Order` + `OrderItem`s and decrements stock; (5) analytics JSON requires admin and returns the expected keys; (6) recommender returns popularity fallback for a new user; (7) search/filter returns correct subset.

---

## 10. Deployment and Security Requirements

- Public HTTPS hosting on **Vercel** (provisional, see O2) with a managed Postgres database. Vercel's filesystem is read-only and ephemeral, so uploaded product images go to **Vercel Blob** through a small custom Django storage backend, and uploads stay under the 4.5 MB request limit. Migrations and demo-data loading run from the build step or locally against the production DB, not on request. Server configuration (WSGI entrypoint, `vercel.ts`/`vercel.json`, env vars) is documented in the README as evidence for the deployment marks.
- `DEBUG=False`; custom 404/500 templates; `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` set.
- `SECRET_KEY`, DB credentials and other secrets only in environment variables; `.env` git-ignored; `.env.example` committed.
- `python manage.py check --deploy` passes without serious warnings (screenshot for report).
- Secure cookies, HSTS, SSL redirect, `X_FRAME_OPTIONS`, content-type nosniff.
- Demo data: ≥ 3 categories, ≥ 20 products, and demo accounts: 1 administrator, 1 privileged user, 1 regular user (demo passwords only).
- Static files served via WhiteNoise **[my call]**; app server Gunicorn.

---

## 11. Deliverables Checklist

- [ ] Presentation (PDF) — features, ER diagram, recommender explanation, References slide
- [ ] Source ZIP (no venv, `.env`, local DB)
- [ ] Links file: GitHub URL, deployed URL, video URL, demo credentials
- [ ] Report: AI-use declaration, implementation decisions, Lighthouse scores, `check --deploy` screenshot
- [ ] Demo video ≤ 5 min, unlisted on YouTube, narrated, **no code shown** (missing = −10)
- [ ] GitHub repo with regular commits

---

## 12. Traceability to the Marking Scheme

| Marks | Item | Requirements |
|---|---|---|
| 10 | Presentation | §11, this SRS |
| 6 | Dynamic catalogue | FR-CAT |
| 6 | Search + filters | FR-SRCH |
| 10 | In-site admin | FR-ADM |
| 8 | Role security, profile, dashboard | FR-SEC, FR-USR-2/3/4 |
| 4 | Registration + validation | FR-USR-1 |
| 4 | Ratings/likes | FR-RAT |
| 4 | Recommender | FR-REC, §7 |
| 6 | Cart + order history | FR-ORD |
| 6 | Other advanced features | FR-ISO, wishlist |
| 6 | Analytics dashboard | FR-ANA, §8 |
| 6 | Models (≥ 4) | §5 |
| 6 | Design / interaction | §6, Bootstrap theme |
| 3 | Framework use | Bootstrap 5 |
| 5 | Repo quality, ≥ 5 tests | §9 |
| 10 | Deployment | §10, FR-ERR |

---

## 13. Suggested Build Order (milestones)

1. Repo, project skeleton, settings split, `.env`, first deploy (prove hosting early).
2. Models + migrations + demo data fixtures.
3. Catalogue, search and filters.
4. Auth, roles, profile, security mixins.
5. In-site admin CRUD.
6. Ratings (AJAX), wishlist, cart, orders.
7. View/search logging, recommender, user dashboard.
8. Analytics JSON + Chart.js dashboard.
9. Isometric hero and scroll interactions (art arrives progressively).
10. Tests, accessibility and Lighthouse pass, custom error pages, `check --deploy`.
11. README, video, report, slides.

Doing the deploy in step 1 and building the models for logging (`ProductView`, `SearchLog`) early avoids the two classic late failures: hosting surprises and a dashboard with no data.

---

## 14. Open Items

- O1. **Final-submission date** ("last day of classes") — unknown for now; milestones stay undated.
- O2. **Hosting: Vercel** (Python/Django runtime) with Postgres from the Vercel Marketplace (e.g. Neon) and Vercel Blob for product images. **Provisional**: step 1 of the build order is a deploy spike that must prove Django + Postgres + image uploads work. Fallback if it doesn't: Render or similar.
- O3. ~~Privileged User definition and brand search~~ — **confirmed**.
- O4. ~~Shop name "Stagger"~~ — **confirmed**.
