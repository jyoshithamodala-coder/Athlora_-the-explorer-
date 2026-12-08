# Athlora project scope — final release

## User experience and design

- Screenshot-inspired sage-green public homepage and Discover page.
- One shared dashboard shell across Coach, Trainee, Coach + Trainee, Just to Play and Organization. Only navigation items, data and actions vary by the active account mode.
- Local image assets for hero, category, coach, trainee, Just to Play and organization sections, with additional editorial gallery imagery.
- Four categories only: Dance, Esports, Sports & Games, Combat Training. Study is fully excluded.

## Accounts and permissions

- Trainee: Trainee + Just to Play.
- Coach: Coach + Just to Play.
- Coach + Trainee: Coach + Trainee + Just to Play.
- Organization: Organization only.
- Just to Play is a mode inside a personal account, not a separate account type.

## Main features

- Flask authentication, JWT sessions, profile and location updates, coach profile/availability.
- MySQL persistence for accounts, venues, bookings, reschedule requests, payments, ledgers, messages, notifications and esports challenges.
- Leaflet/OpenStreetMap map, Athlora venue search plus Nominatim place search/reverse search, browser geolocation, saved real venue pins, shared organization-created subcategories and Open-Meteo weather.
- Coach and venue booking with overlap prevention, role-based approval, booking history, notifications and trainee-initiated rescheduling.
- Razorpay test checkout and server-side verification; transaction history and CSV export; 60% coach / 40% platform organization coaching ledger allocation; 100% venue organization allocation.
- Esports public Player Tags, leaderboards, friend requests, accepted-friend-only chat, challenges, opponent-confirmed match results and community rating updates.
- In-app messages, Chart.js ledger charts, QR booking references.
- Optional integrations for sports data, IGDB, Resend, Supabase Storage and Sentry.

## Boundaries

- No fake/demo accounts, venues, transactions, bookings or map pins are seeded.
- API keys, domain, payment gateway account, Resend sender domain, Supabase bucket and Render account are supplied/configured by the deploying owner.
- Internal ledger allocations do not automatically transfer money to coaches. Razorpay Route/linked accounts and marketplace onboarding are separate production tasks.
- Full IANA timezone support for international booking availability, refunds/disputes automation, live moderation, abuse reporting, identity verification, legal review and security penetration testing are production extensions.
