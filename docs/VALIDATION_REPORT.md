# Athlora consolidated release — validation report

Validation completed for this packaged source release:

- `python -m py_compile backend/app.py tests/smoke_test.py tests/regression_helpers.py` — passed. This verifies Python syntax/bytecode compilation; it is not a live server/database test.
- `node --check frontend/app.js` — passed.
- `node tests/static-check.cjs` — passed. Checks required public-page text, Study exclusion, the single shared dashboard shell, role modes, Flask route presence, JWT subject handling, booking-lock protections, payment locking, QR routes/token handling, table requirements, local image references, Render services and exclusion of `.env`.
- `python tests/regression_helpers.py` — passed. Checks MySQL `TIME` (`timedelta`) conversion, JSON serialization of MySQL `TIME`, and the standalone phone payment page's displayed amount, PAY/DON'T PAY controls and no-cache headers.
- `render.yaml` — parsed successfully with PyYAML; both the Singapore private MySQL service and public Flask web service are present.
- MySQL schema contains 19 `CREATE TABLE IF NOT EXISTS` statements, including shared activity subcategories, esports friendship data and demo QR payment sessions.
- Migration 004 extends payment provider/status values and creates the one-time QR session table. Existing databases should run migration 004 after migrations 002 and 003; they should not re-import the full schema.
- Static image references resolve to the files bundled in `frontend/assets` (12 local WebP images included).
- The release does not include `.env`, `.venv`, or private credentials.
- ZIP integrity was checked after archive creation.

## Tests not run in this build environment

- Flask test-client smoke tests were not executable here because Flask, Flask-Cors, PyMySQL and Werkzeug are not installed in the packaging runtime, and package-network access was unavailable. The test script is included for execution on the user's machine after installing `backend/requirements.txt`.
- No live MySQL server was available here to execute the migrations or test booking/payment transactions against the user's database.
- No live phone-on-Wi-Fi Google Lens scan was possible here. The README documents the required local host binding, `ATHLORA_PUBLIC_URL` setting and Windows Firewall access.
- No external provider calls or Render deployment were performed. Provider credentials belong to the project owner and are not embedded in this archive.

## Demo QR payment behaviour

- An authenticated trainee can create a short-lived, booking-specific QR for an accepted booking.
- The phone page displays the amount from the server-side booking record and exactly two choices: PAY and DON'T PAY.
- PAY records a clearly labelled simulated payment and applies the configured ledger allocation (60% coach / 40% platform organization for coaching, or 100% venue organization for venue bookings).
- DON'T PAY records a distinct `cancelled` payment attempt and leaves the booking unpaid.
- QR tokens are random, stored as SHA-256 hashes, expire after 10 minutes and are processed once under a database row lock.
- The desktop polls the authenticated session status and updates after the phone responds.
- No UPI intent, bank transfer, Razorpay charge or real-money movement is performed.

This report distinguishes syntax/static/helper checks from live integration tests. It does not claim that all third-party services or the user's local production environment have been exercised.
