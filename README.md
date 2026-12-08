# Athlora — complete Flask + MySQL project

Athlora is an activity discovery, coaching, venue-booking and community platform. This release contains the website, Flask API, MySQL 8 schema, local development setup, Render deployment configuration, documentation and tests.

## Important design rule: one shared layout

The public homepage and Discover page retain the screenshot-inspired sage-green design, editorial hero, category cards and imagery. All signed-in account types use **one shared dashboard shell** (same overall page structure, content panel, sidebar styling, typography, buttons, cards and responsive rules). Only the account-specific menu items and information inside that shared shell change. There are not separate unrelated dashboard templates for Coach, Trainee, Coach + Trainee, Just to Play and Organization.

## Categories and accounts

The only activity categories are Dance, Esports, Sports & Games and Combat Training. Study has been removed.

- Trainee account: Trainee mode and Just to Play mode.
- Coach account: Coach mode and Just to Play mode.
- Coach + Trainee account: Coach, Trainee and Just to Play modes.
- Organization account: Organization mode only.
- Just to Play is a personal-account mode, not a separate account type.

No demo users, demo venues, fake map pins, demo bookings, sample payments or preloaded ledger balances are inserted. The schema starts empty. The public category content and included editorial imagery are design content, not fake user-generated listings.

## Project structure

```text
ATHLORA_FINAL/
├── frontend/                 # Homepage, Discover, shared dashboard shell, JS and image assets
├── backend/                  # Flask API, requirements and production Dockerfile
├── database/
│   ├── schema.sql            # MySQL 8 schema (18 tables; no demo user or venue data)
│   └── Dockerfile            # MySQL 8.4 image that initializes schema on first volume creation
├── docs/                     # Project report, scope and deployment checklist
├── tests/                    # Static and smoke checks
├── docker-compose.yml        # Optional local Docker setup
├── render.yaml               # Render private MySQL + Flask web service in Singapore
└── .env.example              # Local configuration template; contains no live credentials
```

## Option A — run locally using your existing Windows MySQL and VS Code

You do not need Docker if Python and MySQL Server are already installed.

1. Extract the ZIP and open the `ATHLORA_FINAL` folder in VS Code.
2. If this is a **brand-new empty database**, create the `athlora` database and import `database/schema.sql` once.
3. If you already imported an **earlier Athlora schema**, do not re-import `schema.sql`. Back up the database first, then open and execute `database/migrations_002.sql`, `database/migrations_003.sql`, and `database/migrations_004_demo_qr_payments.sql` in MySQL Workbench. These add shared activity subcategories, esports friendship tables and the theme/capacity/payment metadata while preserving existing account and booking data.
4. Create a Python virtual environment from the project root:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

5. Install requirements:

   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -r backend/requirements.txt
   ```

6. Copy `.env.example` to `.env`. Set `MYSQLHOST=127.0.0.1`, `MYSQLPORT=3306`, your MySQL username/password, `MYSQLDATABASE=athlora`, a random `JWT_SECRET` of at least 32 characters, and `DEMO_QR_PAYMENTS=1` for local demo QR payments. For coaching demo allocations, also set `PLATFORM_ORGANIZATION_ID` to the ID of your registered platform Organization account. Do not share or commit `.env`.
7. Start Flask from the project root:

   ```powershell
   python -m flask --app backend/app.py run --host 0.0.0.0 --port 5000
   ```

8. Open `http://127.0.0.1:5000` on the PC. For Google Lens QR scanning from a phone, set `ATHLORA_PUBLIC_URL` in `.env` to the PC Wi-Fi IPv4 URL (for example `http://192.168.1.20:5000`), keep the phone and PC on the same Wi-Fi and allow Flask through Windows Firewall on private networks. Check `http://127.0.0.1:5000/api/health`; it should return `ok: true` and `database: connected`.

Stop Flask with `Ctrl+C`. Keep the `.venv` folder and `.env` file local; neither should be uploaded to GitHub.

### Optional local Docker setup

Docker is optional. If you use `docker compose`, it starts its own isolated MySQL service and Flask container; it does not use the MySQL Workbench server on your PC. Set `COMPOSE_MYSQL_PASSWORD`, `COMPOSE_MYSQL_ROOT_PASSWORD` and `JWT_SECRET` in `.env`, then run `docker compose up --build`. Open `http://localhost:5000`.

## Option B — deploy all application hosting on Render

This release uses Render for **both** the public Flask web service (Flask serves the frontend and `/api/*` on the same origin) and a private MySQL 8.4 service. No Netlify frontend is required. Both Render services are configured for Singapore in `render.yaml` so the web service can reach MySQL over Render's private network.

1. Push the contents of the extracted project folder to a private GitHub repository. Keep the root `render.yaml` at the repository root. Do not upload `.env`, `.venv`, local database dumps or secrets.
2. Open the Render Dashboard and select **New → Blueprint**. Connect the repository and review the Blueprint before applying it. It defines `athlora-mysql` as a private MySQL service and `athlora-web` as the public Flask web service.
3. Review the plan and disk charge shown by Render before confirming. The MySQL private service uses a persistent disk mounted at `/var/lib/mysql`; the initial database image runs `database/schema.sql` when MySQL initializes a brand-new empty data directory.
4. Render generates separate secure MySQL app/root passwords and a `JWT_SECRET`. The Blueprint references the MySQL host and app password from the private service. Add external API credentials later in the Flask service's Environment settings.
5. Wait for MySQL to become ready, then Flask to deploy. Open the `athlora-web` service URL and test `/api/health`. It must report a connected database.
6. Register your own Organization, Coach, Trainee and/or Coach + Trainee accounts. Create the platform Organization account and set `PLATFORM_ORGANIZATION_ID` to its numeric user ID before testing 40% coaching platform allocation.
7. For ongoing operations, take database-aware backups with `mysqldump` and verify that a restore works. A persistent disk is storage, not a backup strategy.

### Render notes

- The MySQL service is private and has no public database endpoint. Flask connects using the internal hostname and port 3306.
- The MySQL disk must remain mounted at `/var/lib/mysql`; only data under the mounted path persists across instance replacement.
- The MySQL schema is auto-imported only when the database starts with a fresh/empty data volume. Never remove the disk or wipe the data directory to rerun schema initialization after live data exists.
- When changing the SQL schema after deployment, use versioned migration scripts and a database backup. Do not simply rerun the initial schema against production without reviewing it.
- Render hosting and persistent storage are paid resources. Review the plan and current pricing in the dashboard before provisioning.

## Third-party integrations and credentials

The integration code is included, but third-party services cannot authenticate until you create accounts and add your own keys in the Flask service's Render Environment or local `.env`. Never put private API keys in `frontend/app.js` or `index.html`.

| Feature | Provider | Configuration | Status without credentials |
|---|---|---|---|
| Map and tiles | Leaflet + OpenStreetMap | no key for standard tile usage; follow tile policy | Available with internet access |
| Address search/reverse geocoding | Nominatim | `GEOCODING_USER_AGENT` identifying the application; include a real contact address and respect Nominatim policy | Available subject to Nominatim usage policy |
| Browser location | Browser Geolocation API | user permission; HTTPS in production | Available when permission granted |
| Weather | Open-Meteo | no key for standard forecast endpoint | Available with internet access |
| Football data | API-Sports or football-data.org | `API_SPORTS_KEY` or `FOOTBALL_DATA_TOKEN` | Disabled until one key is added |
| Game catalogue | Twitch OAuth + IGDB | `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET` | Disabled until keys are added |
| Payment | Razorpay | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Disabled until test keys are added |
| Transactional email | Resend | `RESEND_API_KEY`, verified `EMAIL_FROM`, `SUPPORT_EMAIL` | In-app notifications still work; email disabled |
| Image storage | Supabase Storage | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET` | URL-based venue images work; uploads disabled |
| Charts | Chart.js | loaded by frontend CDN | Requires internet access |
| Booking QR | QRCode.js | loaded by frontend CDN | Requires internet access |
| Error monitoring | Sentry | `SENTRY_DSN` | Optional; disabled until configured |

The `/api/integrations/status` endpoint reports whether optional credentials are present; it does not expose secrets. Before using public Nominatim from a deployed app, set `GEOCODING_USER_AGENT` to identify Athlora and include a real contact address. Provider credentials and service quotas can change, so test every integration in its provider's test/sandbox environment before production use.

## Newly included workflows

- Organization-managed activity subcategories are stored in the shared `activity_subcategories` table and become selectable by Coaches and Trainees after publication.
- Venue discovery searches Athlora listings by venue name, activity, subcategory, address, category and organization; address geocoding is a separate fallback.
- Venue cards and map markers are linked to the same result set. Organizations can create/edit venue details and coordinates.
- A common top-right profile menu supports profile editing, avatar upload and the global light/dark theme preference. Supabase credentials are required for hosted image upload; without them the upload route reports that storage is not configured.
- Esports includes public-opt-in player tags, leaderboards, friend requests, accepted-friend chat access, challenges and opponent-confirmed result reporting. Ratings are community ratings, not official publisher rankings.
- Transaction History combines payment status and account ledger entries, with filters and CSV export. Records appear only after real user activity; there are no seeded demo transactions.
- Trainee coaching requests and rescheduling use date/time selection. MySQL named locks and capacity checks protect concurrent venue/coaching slot reservations; the first successful reservation consumes available capacity.

## Account features and booking rules

- Coaching requests are initiated in Trainee or Just to Play mode and must fit a coach's published weekly availability.
- Only the assigned coach can accept/decline coaching requests. Only the venue-owning Organization can accept/decline venue requests.
- MySQL named locks serialize competing booking insertions for a coach or venue; overlapping pending, accepted or reschedule-pending reservations are rejected.
- Only the trainee who owns a booking can initiate a reschedule. Coaches/venue organizations can accept or decline it; decline restores the original booking status and time.
- Booking history retains pending, accepted, declined, reschedule-pending, cancelled and completed records.
- Coaching payment becomes available only after acceptance. Razorpay signature and provider payment status are checked server-side. A verified captured coaching payment allocates 60% to the coach ledger and 40% to `PLATFORM_ORGANIZATION_ID`; venue payment allocates 100% to the venue-owning organization ledger. Payment allocation is idempotent per payment record.
- Ledger shares are internal records, not automatic bank payouts. Coach bank payouts require a separate Razorpay Route/linked-account marketplace setup and verification.
- Email notifications are a secondary channel; in-app notifications are stored in MySQL.
- Esports challenges require an opponent Athlora account. The community rating updates only after the opponent confirms a reported result; it is not an official publisher ranking.

### Time handling

Availability weekdays use Sunday as day 0 to match the frontend. Session/slot date-time strings without an explicit offset are interpreted as local wall-clock times for the participating coach/venue. For a multi-time-zone production launch, add an explicit IANA timezone to every coach and venue and convert times at the API boundary; this release does not provide full time-zone scheduling across countries.

## Production readiness / honest limitations

This is a deployable application foundation, not a claim that third-party provider accounts have been activated. Before accepting live money or onboarding the public, configure Razorpay webhooks, auto-capture/refunds/disputes and linked-account payouts; verify sender domains for email; configure Supabase bucket policy; set up domain/HTTPS, backups and restores, rate limiting, monitoring, privacy/terms, abuse reporting, moderation, audit logs and security review. Nominatim is rate-limited and should be replaced with a suitable geocoder when volume grows. API-Sports, football-data and IGDB quotas are governed by their respective accounts.

No live external API call or Render deployment can be verified from this package-build environment because provider credentials and your hosting account are private. Local static checks, Python compilation, frontend syntax checks, Flask test-client smoke tests (with database calls mocked), SQL/schema checks and ZIP integrity are included in the release validation report.


## Athlora demo QR payment (no real money)

For an accepted booking, the trainee selects **Pay by QR**. Athlora creates a short-lived, booking-specific QR URL. Scan it with Google Lens on a phone; the page shows the server-calculated amount and exactly two choices: **PAY** or **DON'T PAY**. PAY records a clearly labelled `demo_qr` payment and applies the configured demo ledger split. DON'T PAY records a distinct `cancelled` payment attempt and leaves the booking unpaid. The transaction history labels it `Not paid (DEMO)`. No UPI intent, bank transfer, Razorpay charge or real-money movement occurs.

For local phone scanning, run Flask so other devices on your Wi-Fi can reach it:

```powershell
python -m flask --app backend/app.py run --host 0.0.0.0 --port 5000
```

Set `ATHLORA_PUBLIC_URL` in `.env` to your PC's Wi-Fi IPv4 address, e.g. `http://192.168.1.20:5000` (find it with `ipconfig`). Allow Python through Windows Defender Firewall on private networks if prompted. The phone and PC must use the same Wi-Fi. For a deployed site, use its public HTTPS origin. On Render, `DEMO_QR_PAYMENTS` defaults to `0`; enable it only when you deliberately want demo transactions. QR tokens are random, stored hashed, expire after 10 minutes and can be used once.

Run `database/migrations_004_demo_qr_payments.sql` after migrations 002 and 003. It extends the payment provider enum and creates the one-time QR session table. Do not re-import the full schema on an existing database.


### Existing local MySQL database

If this is an upgrade from the earlier Athlora package, do not import `schema.sql` over the existing database. Keep the current `athlora` database and run the migrations in order: `migrations_002.sql`, `migrations_003.sql`, then `migrations_004_demo_qr_payments.sql`. Migration 004 adds the demo QR session table and the `demo_qr`/`cancelled` payment values. Review and execute each migration once in MySQL Workbench. The demo payment phone page requires `DEMO_QR_PAYMENTS=1`.

For coaching-session demo payments, set `PLATFORM_ORGANIZATION_ID` to the numeric MySQL `users.id` of a registered Organization account designated as the Athlora platform recipient. This account receives the 40% coaching share; the coach receives 60%. Venue demo payments credit 100% to the venue-owning organization. Do not guess this ID—read it from your database. If it is not configured, coaching QR payment creation will return a clear setup error instead of creating an incomplete ledger record.
