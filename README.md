# Copper Courtyard — Restaurant Management System

An original, responsive full-stack vegetarian restaurant website based on the provided restaurant flowchart, six Level 1/Level 2 data-flow diagrams, ER diagram and Vahanvati Django reference project.

## Stack
HTML5, custom CSS, Bootstrap 5.3.8 (local CSS and JS), vanilla JavaScript, Python, Django 5.2, SQLite, Pillow, qrcode. Food photography is AI-generated. The site is a local development/academic project, not an already-deployed website.

## Windows / VS Code: quick start
1. Extract the entire ZIP. Open the Copper_Courtyard folder in VS Code.
2. In terminal (PowerShell), run:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

If PowerShell blocks activation, open CMD and use `.venv\Scripts\activate.bat`, or run `setup_windows.bat`. For future runs, use `run_windows.bat`. Open http://127.0.0.1:8000. On Linux/macOS use `sh setup_linux.sh`.

The included database has demo menu, inventory, tables and accounts. The seed command is idempotent and does not reset existing passwords. A fresh DB can be created by moving db.sqlite3 out of the folder and running migrate and seed_demo. Python 3.10+ is required; 3.12 was used to test.

## Demo logins (local only)
All demo accounts have the password **CopperDemo@2026**.

| Role | Email | Access |
|---|---|---|
| Admin | admin@copper.local | /panel/ full operations + /django-admin/ maintenance |
| Staff | staff@copper.local | /panel/ kitchen, orders, tables, delivery, attendance, reviews, ingredient/recipe view |
| Rider | rider@copper.local | /panel/ staff access, can be assigned to delivery |
| Customer | customer@copper.local | Website, reservations, shopping cart, payment, orders |

The same sign-in page automatically routes operators to /panel/ and customers to the menu. Public registration never creates admin/staff privileges. Create real staff through the admin panel. Do not deploy the demo accounts or their password.

## Payment — important
The supplied new QR image is in static/img/merchant-qr.webp. The recipient fields in config/settings.py match the visible UPI ID and payee of that upload. Environment variables RESTAURANT_UPI_ID and RESTAURANT_UPI_NAME override the dynamic QR (replace the original QR asset too if changing merchants).

1. Customer checks out. Django calculates the amount, stores order price/tax/fee snapshots and generates a UPI URI and QR with that exact amount.
2. The customer scans the dynamic QR in their UPI app (or opens that app on a compatible phone). An original merchant-QR fallback is included; enter the exact amount manually.
3. After a real payment the customer enters the bank-generated UTR/reference. An attempt is stored in PENDING status. This is **not proof of payment**.
4. Admin opens /panel/payments/, compares payee receipt, transaction reference and amount with their own bank/UPI app, checks the confirmation checkbox, and clicks Verify payment. Only then is the order CONFIRMED and kitchen actions enabled. A rejected reference can be retried.
5. Eligible cancellation of a verified pre-acceptance order creates a refund request. Admin sends actual refund outside the app, then records its external refund UTR with the confirmation checkbox. No automated money movement is claimed.

**Do not actually transfer money when testing the demo.** Automated tests use isolated test records, not a live payment. Automatic confirmation, payment provider webhooks, refunds via API, merchant onboarding and reconciliation are not part of this manual-QR integration.

## Customer workflow
Browse /menu/ → choose dish → add to cart → select service:
- Dine-in: request reservation first; staff approves and assigns a table, then select approved booking.
- Takeaway: choose future pickup date/time.
- Delivery: fill delivery address and phone.
- Optional demo coupon COURTYARD10 (10% discount on order of ₹500 or more; expires one year from seed).
- Payment, verified order tracking (15-second polling), printable bill, cancellation before acceptance, feedback after completion.

## Staff and admin
Staff: orders/kitchen, inventory read-only, table reservation and cleaning, delivery rider assignment, guest feedback response, check in/out. Admin additionally manages menu/category availability, recipes/ingredients, promotions, tables, accounts, employee profiles, payment reconciliation, refunds, reports and CSV files, tax and delivery fee. Dashboard values are derived from SQLite; there is no fake sales data.

## Project layout
- config/ — Django settings, routing, WSGI
- restaurant/ — models, forms, views, URL routing, domain services, admin, migrations, tests and seed_demo
- templates/ — shared layout, customer screens and operations panel
- static/ — bundled Bootstrap, CSS/JS and illustrative photos, uploaded payment QR
- db.sqlite3 — initialized sample database
- docs/ — requirement mapping, eight source diagrams, test summary

## Tests
Run `python manage.py check` and `python manage.py test`. The tests cover registration security, cart pricing, checkout, coupon, manual payment confirmation/retry, refund, order history and feedback, delivery, booking overlap and role/ownership isolation. They use a separate test database.

## Before production
Change the local/demo secret and remove/change all demo accounts. Set DJANGO_DEBUG=0, DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, and real payee environment values; configure HTTPS and static/media hosting. Configure legal restaurant info, live menu/photos, opening times, tax rates, allergen details, delivery boundaries, backups, email/customer notifications, privacy/terms, and an authorized payment gateway if automated confirmation is required. SQLite is suitable for local/small-scale development; use a production database and concurrency validation for high-traffic ordering. Demo tax/fees/prices are placeholders, not legal/tax advice. Never use a customer-entered reference alone as evidence of payment.

## Advanced time-slot reservation update

- Customer: open **Reservations**, enter start/end date and time plus guest count, then press **Check availability**. Each table shows Available, Reserved, Too Small, or (for a current slot) physical Occupied/Cleaning. Submit a preferred table request or request any suitable table. Pending requests do not guarantee a reservation; the table becomes reserved for the selected interval when staff approves.
- Admin/staff: open **Tables & bookings** at /panel/bookings/. By default, it shows the next 90 minutes. Use the slot start/end fields to inspect another interval. Each card shows the slot-specific status, physical state now and next approved reservation (including reservations outside the selected slot). For a current slot, occupied/cleaning physical status takes precedence. A future reservation does not block an otherwise available earlier or later slot.
- Approval choices are filtered by capacity and overlapping approved/seated reservations. Availability is checked again on submission and approval. SQLite IMMEDIATE transactions serialize booking writes; an invalid or stale assignment is rejected. Back-to-back slots are allowed when one ends exactly as the next begins.
- Seating is permitted only during an approved reservation's interval, while the table is physically free and no other guests are seated. Vacating changes the table to Cleaning; marking it cleaned restores physical Available. Other future approved reservations remain reserved.
- Cancel an eligible approved reservation to release only that slot. An active associated order must be cancelled first.
- RESERVED is a computed slot status, not a permanent physical state stored in the table row. This avoids making tomorrow's booking block the entire day.

### Upgrade from the earlier ZIP without losing your local data

The modern frontend update adds the ContactMessage database model through migration 0002. Existing tables, orders, users and reservations are preserved. Run migrate after restoring your backed-up database. If you already created customer accounts, reservations or orders in the earlier project on your PC:

1. Stop the old development server (Ctrl+C).
2. Back up its `db.sqlite3` file in a separate location.
3. Extract this updated ZIP into a new folder (do not overwrite your old project).
4. Replace the bundled demo `db.sqlite3` **in the new folder only** with a copy of your backed-up old database. If you uploaded images to the old project's `media/` folder, copy it too.
5. Use a virtual environment, install requirements, run `python manage.py migrate`, then `python manage.py runserver`.

If starting from scratch, keep the supplied demo database. The original merchant QR, menu data, previous backend features and diagrams are retained. The frontend is redesigned.


## Modern frontend update

- Responsive customer navigation with animated hamburger, current-page indicators, mobile cart and accessible keyboard interaction.
- Editorial home page with dynamic signature menu items and exact database prices, original illustrative hospitality/interior photos, ambience gallery, About and Contact sections.
- Separate About and Contact pages. Contact enquiries are saved to SQLite and displayed at **Admin panel → Contact inbox**. The admin can mark messages as read; staff and customers cannot access the inbox. Email is not sent automatically.
- Shared form styling and validation, searchable dropdowns with keyboard navigation and selected-option highlight (Tom Select 2.4.3), themed calendar and time selection (flatpickr 4.6.13), password visibility, number steppers and responsive hover/focus transitions. The original controls and Django validation remain in place. Supports reduced-motion preferences.
- Local Bootstrap, Bootstrap Icons, Tom Select, flatpickr, Manrope and Playfair Display assets; no CDN needed during normal use. Their licenses are in static/vendor/.
- Existing backend workflows, reservation availability and manual UPI verification are retained.

Set your actual contact details using these optional environment variables, for example in PowerShell before running the server:

```powershell
$env:RESTAURANT_CONTACT_EMAIL = "your-real-email@example.com"
$env:RESTAURANT_CONTACT_PHONE = "your-real-phone"
$env:RESTAURANT_ADDRESS = "your-real-restaurant-address"
$env:RESTAURANT_HOURS = "your-real-opening-hours"
python manage.py runserver
```

Unset contact details are omitted rather than displaying a false address/phone. The new photographs are AI-generated illustrative imagery, not verified photographs of a real restaurant. Replace them with actual business photos before publication. Add spam protection/rate limits and a privacy policy before exposing the contact form publicly.

## Premium Admin & Staff interface update

This revision is based on the Copper Courtyard cream, forest-green and copper
theme from the supplied Restaurant1 ZIP. The public design, existing SQLite
business data, QR asset, reservation conflict rules and actual payment
reconciliation workflow are retained.

- A fixed green/copper **Top** button is visible on all storefront and
  operations pages, even before scrolling or without JavaScript. It includes
  scroll progress and respects reduced-motion preferences.
- Both operations roles share a redesigned sidebar, mobile navigation and
  dashboard, animated KPI cards, modern forms, dropdowns, date/time controls,
  status chips, and better spaced action groups.
- Catalog tables now have search, pagination and applicable status/category
  filters. The menu displays photos, dish details, price, an availability
  switch and a separate Edit action. Featured is a badge instead of True/False.
- Changing menu availability saves on the server through a CSRF-protected POST.
  The visual state and counts change after the server confirms success.
  Admin authorization remains required; staff cannot edit the menu.
- On narrow screens, the operations tables become labelled cards; destructive
  and primary actions remain visually distinct and separated.
- The built-in Django maintenance admin at /django-admin/ remains available as a
  separate utility; the main custom Admin and Staff workspace is /panel/.

### Updating an existing local installation
1. Stop the previous development server.
2. Extract this ZIP to a NEW folder. If you changed the database in your local
   installation, first back it up and copy your own db.sqlite3 into the new
   project; do not replace your personal data with the bundled demo database.
   Back up and copy your media folder too if you uploaded any photos.
3. Activate your existing compatible virtual environment or create one with
   python -m venv .venv, then install requirements and run migrations:
   
   ```powershell
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   python manage.py migrate
   python manage.py runserver
   ```
4. Open http://127.0.0.1:8000/ and use Ctrl+F5 to clear cached assets. The admin
   and staff demo accounts are listed above. Change demo passwords before use.
