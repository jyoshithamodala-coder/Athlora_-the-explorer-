# Athlora final deployment checklist

## Local Windows setup (VS Code + installed MySQL)

- [ ] Extract the ZIP and open the root folder `ATHLORA_FINAL` in VS Code.
- [ ] Confirm MySQL Server is running and the `athlora` database exists.
- [ ] For a fresh database, import `database/schema.sql` once. For an existing earlier Athlora database, back it up and execute `database/migrations_002.sql`, `database/migrations_003.sql`, and `database/migrations_004_demo_qr_payments.sql` in that order; do not re-import the full schema.
- [ ] Create `.env` by copying `.env.example`; set local MySQL details and a random JWT secret (32+ characters).
- [ ] Activate `.venv` and install `backend/requirements.txt`.
- [ ] Start Flask with `python -m flask --app backend/app.py run --host 0.0.0.0 --port 5000` (needed for phone scanning on the same Wi-Fi).
- [ ] Check `/api/health` returns `ok: true` and `database: connected`.
- [ ] Register real accounts with your own email addresses. There are no demo accounts.

## Functional tests

- [ ] Confirm the same public homepage/Discover layout before and after login.
- [ ] Confirm all five account modes use the same dashboard shell; role-specific menu/content can differ.
- [ ] Confirm categories are Dance, Esports, Sports & Games and Combat Training only; Study is absent.
- [ ] Confirm Trainee and Coach can switch to Just to Play; Coach + Trainee can switch among all personal modes; Organization cannot switch to Just to Play.
- [ ] Publish a venue from an Organization account using a real map search or clicked map point.
- [ ] Confirm venue pin is stored in MySQL and shown to other users.
- [ ] Set weekly coach availability and test bookings inside and outside the hours.
- [ ] Submit two overlapping requests for the same coach; the second must fail.
- [ ] Submit two overlapping requests for the same venue; the second must fail.
- [ ] Confirm coach decides coaching requests and venue organization decides venue requests.
- [ ] Confirm only the trainee can propose rescheduling; test accept and decline; decline must retain original slot.
- [ ] Confirm booking history retains declined and completed records.
- [ ] Confirm notifications persist when email is not configured.
- [ ] Confirm organization-created subcategories appear in coach profiles and trainee discovery.
- [ ] Test map search by venue name, category, subcategory and address; verify cards and map markers match.
- [ ] Test transaction history for trainee, coach and organization roles, including captured/created/failed/cancelled/refunded status visibility and CSV export.
- [ ] Confirm esports chat is unavailable until a friend request is accepted; test challenge acceptance and opponent-confirmed results.
- [ ] Test esports challenge, opponent acceptance, result report and opponent confirmation.

## Render one-platform deployment

- [ ] Push project root to private GitHub repository; do not upload `.env` or `.venv`.
- [ ] Create Render Blueprint from root `render.yaml`.
- [ ] Review cost before provisioning private MySQL service, 10 GB persistent disk and Flask web service in Singapore.
- [ ] Wait for private MySQL to initialize the empty persistent disk and run `database/schema.sql` once.
- [ ] Wait for Flask deployment and verify `/api/health` reports database connected.
- [ ] Register platform Organization account; set `PLATFORM_ORGANIZATION_ID` in Render to its database user ID.
- [ ] Configure optional API credentials only as server-side environment variables.
- [ ] Test HTTPS geolocation, place search, weather, maps and browser console.
- [ ] Test Razorpay test transactions and ledger allocations; do not accept live money until marketplace payouts/refunds/webhooks are complete.
- [ ] Configure scheduled database backups and test restore from `mysqldump`.


## Demo QR payment setup

- Existing databases: run `database/migrations_004_demo_qr_payments.sql` after migrations 002 and 003.
- Local development: set `DEMO_QR_PAYMENTS=1` in `.env`; for phone scanning run Flask with `--host 0.0.0.0`, set `ATHLORA_PUBLIC_URL` to the PC's Wi-Fi IPv4 URL, and allow the port on private Windows Firewall networks.
- Render: `DEMO_QR_PAYMENTS` defaults to `0`. Enable it only when knowingly using simulated demo transactions. This is not a real payment gateway and must not be represented as money collected.
- Coaching payment simulation requires `PLATFORM_ORGANIZATION_ID` to reference a registered Organization account to record the 40% organization ledger allocation.
