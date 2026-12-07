# NOVA Parfums store

Full online perfume store: storefront, REST API, SQLite database, customer accounts, and an admin dashboard.
Needs only Python 3.9+ (no packages to install).

## Run
    python3 server.py
Open http://localhost:8000. On the first run the terminal prints the admin email and a random password.
To choose your own: `ADMIN_EMAIL=you@mail.com ADMIN_PASSWORD='long-password' python3 server.py` (on a fresh database).
Admin panel: http://localhost:8000/#admin. Other options: `PORT=8080`, `NOVA_DB=/path/nova.db`.

## Deploy
This store needs a Python web service; GitHub Pages cannot run its API or save orders. The included `render.yaml` deploys the app to Render with a persistent disk for SQLite. Push the repository to GitHub, then create a Blueprint in Render from that repository. The persistent disk requires a paid Render service.

The initial admin email is `admin@nova.local`. Render generates the initial `ADMIN_PASSWORD`; retrieve it from the service's environment settings, then change it after signing in. Do not commit credentials or the SQLite database.

## What the server does
- Products, reviews, and stock live in SQLite (`nova.db`, created automatically).
- Passwords are hashed with scrypt; sessions are random tokens that expire after 14 days; login is rate limited.
- Orders are priced on the server (prices, discount code, and shipping are never trusted from the browser); stock is checked and reduced in one transaction. Cancelling an order puts the stock back.
- Customers and admins have separate permissions: every `/api/admin/*` call needs an admin session.

## API
Public: `GET /api/products`, `GET /api/coupon?code=`, `POST /api/register|login|logout|orders|reviews|messages`
Customer: `GET|PUT /api/me`, `GET /api/my/orders`
Admin: `GET /api/admin/all`, `POST|PUT|DELETE /api/admin/products[/id]`, `PUT /api/admin/orders/<id>`, `POST|PUT /api/admin/codes`

## Before going live
- Put it behind HTTPS (nginx or Caddy as a reverse proxy) and back up `nova.db`.
- Payment is cash on delivery or a demo card option: connect a real gateway (Paymob, Fawry, Stripe) in `place_order`.
- Shipping rates are fixed (50 EGP Cairo/Giza/Alexandria, 80 EGP elsewhere, free over 3,000 EGP): edit them in `place_order` and in `totals()` in `public/api.js`.
- Replace the sample prices, descriptions, and contact details.
