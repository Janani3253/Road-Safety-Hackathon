# Road Safety Hackathon - LifeLink AI - Mobile Application
# RescuePulse AI

RescuePulse AI is an accident response and emergency rescue coordination prototype. This monorepo contains a FastAPI backend, a React dashboard, a Flutter mobile app, and a Supabase PostgreSQL schema.

## Project structure

```text
RescuePulse-AI/
|-- backend/
|   |-- app/
|   |   |-- core/          # Environment-based settings and error handling
|   |   |-- database/      # SQLAlchemy engine and sessions
|   |   |-- models/        # Initial SQLAlchemy table mappings
|   |   |-- routers/       # Versioned REST and WebSocket routes
|   |   |-- schemas/
|   |   |-- services/
|   |   |-- utils/
|   |   `-- main.py
|   |-- tests/
|   |-- requirements.txt
|   |-- alembic.ini
|   `-- migrations/
|-- dashboard/
|   |-- src/
|   |   |-- assets/
|   |   |-- components/
|   |   |-- hooks/
|   |   |-- layouts/
|   |   |-- pages/
|   |   |-- services/
|   |   `-- types/
|   `-- package.json
|-- mobile/
|   |-- lib/
|   |   |-- core/
|   |   |-- models/
|   |   |-- screens/
|   |   |-- services/
|   |   |-- utils/
|   |   `-- widgets/
|   `-- pubspec.yaml
|-- database/
|   |-- schema.sql
|   `-- seed.sql
|-- docs/
|   |-- api-documentation.md
|   `-- architecture.md
|-- .env.example
`-- .gitignore
```

## Requirements

- Python 3.11 or newer
- Node.js 20.19+ or 22.12+
- Flutter SDK (stable)
- Supabase PostgreSQL project

## Local setup

### 1. Configure Supabase and the backend

From the repository root in PowerShell, create the ignored backend environment file:

```powershell
Copy-Item .env.example backend\.env
```

Set `DATABASE_URL` in `backend\.env` to the Supabase Session Pooler URL with the `postgresql+psycopg://` driver prefix. Do not put credentials in `.env.example` or commit `backend\.env`. Connections use SSL (`sslmode=require`).
Set a high-entropy `JWT_SECRET` and configure `CORS_ORIGINS` with the exact browser origins used by the deployment. The local defaults permit the dashboard origin `http://localhost:54092` and Vite development origins on port `5173`; production must replace them. Keep Google/telephony credentials server-side in `backend\.env`.

Install backend dependencies and check the migration state before starting the API:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m alembic heads
python -m alembic current
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Never run `alembic upgrade` against Supabase unless the exact target, backup,
and pending revisions have been reviewed and explicitly approved. This checkout
requires revisions `20261219_0011` and `20261219_0012` beyond the last
read-only-observed database revision `20261219_0010`; the new emergency
workflows must not be deployed until those schema changes are separately
approved and applied.

Verify the application tables in Supabase SQL Editor:

```sql
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name IN (
    'users', 'incidents', 'hospitals', 'ambulances',
    'victim_assessments', 'hospital_calls', 'rescue_assignments'
  )
ORDER BY table_name;
```

If PowerShell prevents virtual environment activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal and activate again. Alternatively, run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`.

The backend reads `backend\.env`. Swagger UI is at `http://127.0.0.1:8000/docs`.

For read-only migration status and model/schema consistency checks:

```powershell
cd backend
python -m alembic current
python -m alembic heads
python -m alembic check
```

The most recent read-only database check in the prior integration session reported current revision `20261219_0012`, matching the repository head at that time. This is historical information, not a live check; verify the intended deployment target immediately before deployment. Never apply migrations without explicit review and approval.

```powershell
cd backend
python -m alembic heads
python -m alembic current
```

After explicit approval for the confirmed target only, apply the reviewed
pending revision(s) as a separate controlled deployment step.

The matching-related migrations add nullable ambulance/hospital location and readiness/facility fields and optional assessment facility requirements. They do not reset tables or insert sample operational data. Set these optional matching controls in `backend\.env` (defaults shown):

```text
AMBULANCE_MAX_LOCATION_AGE_MINUTES=15
AMBULANCE_MAX_DISTANCE_KM=100
HOSPITAL_MAX_DISTANCE_KM=150
HOSPITAL_DATA_MAX_AGE_MINUTES=60
AMBULANCE_AVAILABILITY_WEIGHT=25
AMBULANCE_DISTANCE_WEIGHT=65
AMBULANCE_FRESHNESS_WEIGHT=10
HOSPITAL_DISTANCE_WEIGHT=50
HOSPITAL_READINESS_WEIGHT=30
HOSPITAL_FACILITY_WEIGHT=20
```

Each ambulance and hospital scoring weight group must total 100. Populate operational coordinates, GPS timestamps, hospital readiness/facilities, and their update timestamp only from verified data sources. No demo availability is seeded. A separately gated synthetic GPS simulation is documented below.

### 2. Run the React dashboard

In another PowerShell terminal:

```powershell
cd dashboard
Copy-Item .env.example .env
npm install
npm run dev
```

Set `VITE_API_BASE_URL` in `dashboard\.env` if the API is hosted elsewhere. The default is `http://127.0.0.1:8000`. Vite serves the dashboard at `http://localhost:5173`.

### 3. Run the Flutter app

In another terminal:

```powershell
cd mobile
flutter pub get
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

For a Windows desktop or web target, use `http://127.0.0.1:8000` instead. For a physical device, use the development computer's LAN IP and ensure the API binds to an address reachable from the device. `API_BASE_URL` is a Dart compile-time setting; no credentials or API keys are bundled in the app.

The user explicitly starts motion monitoring. Android uses a native foreground service with an ongoing notification and wake lock to continue sensor sampling while minimized or locked; this consumes extra battery and must remain visible and user-controlled. iOS and unsupported platforms remain foreground-only. Background Android detections are stored locally and surfaced for review when the app is opened again; they do not silently create or confirm an incident. GPS is requested only after a detection. A possible detection is a rule-based prototype signal, not proof of an accident. No raw sensor samples are uploaded or retained in recent history.

Thresholds and sampling can be set at build/run time (defaults shown):

```powershell
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000 `
  --dart-define=SENSOR_SAMPLE_INTERVAL_MS=100 `
  --dart-define=ACCIDENT_IMPACT_THRESHOLD=24 `
  --dart-define=ACCIDENT_COMBINED_ACCEL_THRESHOLD=12 `
  --dart-define=ACCIDENT_ROTATION_THRESHOLD=3 `
  --dart-define=EMERGENCY_COUNTDOWN_SECONDS=30
```

The mobile app reuses `POST /api/v1/incidents` and the existing verification routes. It creates a pending report when it has permission to obtain a GPS fix; the user may confirm or cancel during the 60-second verification period. A database-backed backend worker independently escalates a still-pending report at the server deadline, even if the mobile countdown is inactive. The worker records the automatic escalation, creates idempotent requests for eligible verified hospitals, and queues emergency-contact SMS only when explicit consent and contact details are present. Countdown silence never counts as user confirmation. Client status remains pending until the server confirms the actual state.

The mobile app stores access tokens with platform secure storage and validates restored sessions through `/api/v1/auth/me`. Android monitoring can continue in the foreground service until the user stops it in the app or notification. A detected background impact is not an emergency report until reviewed in the app. Notification permission, OEM battery policies, restart behavior, sensor thresholds, and screen-locked operation still require physical-device testing.

### Isolated DEMO GPS simulation

The optional dashboard simulation advances synthetic ambulance coordinates and
persists them to the configured database. It is not a live GPS feed, road route,
real vehicle, or dispatch. Keep it disabled for production and only enable it
against an isolated demo database:

1. Set `DEMO_MODE_ENABLED=true` in `backend\.env` and restart FastAPI.
2. Build/run the mobile app with `--dart-define=DEMO_MODE_ENABLED=true`. This
   marks its sensor-generated incident reports as `[DEMO ONLY]`.
3. Use a hospital explicitly named with the `DEMO ONLY -` prefix, create a
   synthetic vehicle whose label starts with `DEMO-`, and provide synthetic
   starting coordinates in the hospital dashboard.
4. Confirm the demo incident and request manually through the normal workflow;
   the hospital user acknowledges and accepts the request, assigns the DEMO
   vehicle, then can advance its simulated position one step at a time.

The backend excludes DEMO hospitals and ambulances from matching unless both
the server flag and DEMO incident marker are present. The hospital and incident
must still meet normal account, verification, status, and eligibility checks.
Disable the server flag and rebuild without the mobile define after a demo.
Coordinates and distances are synthetic/direct-line only; no road navigation,
live ETA, or actual emergency service is provided.

## Verification

Run backend tests from `backend`:

```powershell
python -m pytest
```

Check dashboard compilation and linting from `dashboard`:

```powershell
npm test
npm run build
```

Analyze the Flutter app from `mobile`:

```powershell
flutter analyze
flutter test
```

Check database connectivity via `GET /api/v1/status`; it returns HTTP 503 if PostgreSQL is not reachable. `GET /health` is a liveness check and does not claim database readiness. Apply schema changes through Alembic migrations; `database/schema.sql` is a PostgreSQL reference schema.

Build a local Android debug APK from `mobile`:

```powershell
flutter build apk --debug --dart-define=API_BASE_URL=https://YOUR_API_HOST
```

Do not use the generated debug signing key for production releases. Configure a protected Android release keystore through the platform's Gradle signing properties before building a release APK/AAB.

## Phase 8 hospital response workflow

Phase 8 adds a hospital role and an authenticated hospital operations portal. Hospital accounts must be linked to exactly one active hospital. Hospital applications require administrator review before account creation; public user registration still creates operator accounts only.

The mobile welcome flow separates user registration from hospital applications. User registration records explicit emergency-contact SMS consent. When Twilio is configured, a queued message is submitted only after manual or automatic emergency confirmation; delivery is reported only after a valid provider callback. SMS is disabled by default, automated tests use no provider network, and no emergency message was sent during implementation. Hospital applications collect organization/contact/location details and applicant-reported readiness/facilities/ambulance count. Only an administrator can approve an application and create its hospital-linked account; reported counts are not ambulance inventory or dispatch status.

Hospital requests are stored separately from the existing mock telephony records. A confirmed incident can create up to three requests using recent, administrator-verified hospital and active hospital-account data. A hospital user must acknowledge receipt and submit an accepted, rejected, or information-requested response. An accepted hospital can assign its own available ambulance to that request; the assignment is persisted and authorization-checked. No real hospital call or vehicle dispatch is made.

The most recent read-only database check in the prior integration session reported revision `20261219_0012`, matching the repository head at that time. This is not a live deployment check. Verify `alembic current` and `alembic heads` against the intended database before any approved deployment. The migrations add emergency-contact consent, hospital applications, server escalation, verified-hospital eligibility, and SMS delivery tracking.

```powershell
cd backend
python -m alembic heads
python -m alembic current
```

No migration was executed and no Supabase data was changed during this implementation.

Only these operational fields are configurable: emergency department readiness and an explicit facility list. Bed counts, ICU capacity, live ETA, and trauma readiness are not inferred or fabricated.

## Phase boundaries

Phase 2 provides incident reporting, verification, lifecycle updates, and observational victim assessments through the backend REST API. Phase 3 adds opt-in, rule-based mobile motion detection and a user-controlled emergency verification screen; it is not scientifically validated and may miss or falsely flag events. Phase 4 adds rule-based ambulance and hospital recommendations from explicitly stored matching data. Recommendations are not AI/ML, do not dispatch or book services, and require human verification.

Phase 5 adds API-backed incident details, ambulance/hospital recommendations, human-approved dispatcher coordination, rescue progress history, and mock-only hospital calls. Dispatcher/admin actions are attributed to the authenticated user. Hospital-scoped request responses and ambulance assignment are described in the Phase 8 workflow below. No real ambulance dispatch or hospital call occurs.

Phase 6 adds operator registration, JWT authentication, role authorization, dashboard session validation, and persistent Flutter sessions. Public registration always creates an operator. Dashboard JWTs currently use `localStorage`; Flutter uses secure storage. JWTs are stateless: logout clears the client token but cannot revoke a copied token before expiry, and there is no refresh-token or revocation mechanism.

### One-time first-admin setup

No administrator is created at startup or through public registration. To create
the first administrator, set a randomly generated `ADMIN_BOOTSTRAP_KEY` of at
least 32 characters in the backend process environment, restart the backend,
then make one explicit `POST /api/v1/auth/bootstrap-admin` request with that
value in the `X-Admin-Bootstrap-Key` header and a validated name, email, and
password in the JSON body. The endpoint only creates an active administrator
when no active administrator exists; a PostgreSQL transaction advisory lock
serializes concurrent attempts. It returns no password, password hash, or token.

After confirming that the new administrator can log in, remove
`ADMIN_BOOTSTRAP_KEY` from the backend environment and restart the backend.
When the setting is absent the bootstrap endpoint is disabled. Normal public
registration remains operator-only.

## Phase 7 readiness and deployment

The backend Docker image runs as a non-root user and has an HTTP liveness health check. `docker-compose.yml` reads `backend\.env`; it does not automatically migrate the database. Start it with `docker compose up --build` only after configuring the environment and confirming that the database schema matches the code. Review and explicitly approve each pending migration for the intended target before applying it; do not treat `upgrade head` as a routine startup command.

Google Places discovery and Google Routes are optional, server-side adapters configured with `GOOGLE_PLACES_API_KEY` / `GOOGLE_ROUTES_API_KEY` (or the configured Maps key fallback). Keys must not use `VITE_` names or be bundled into the dashboard. Provider results are not hospital readiness or live ambulance ETA. Live Google credentials and quota behavior have not been verified. Telephony remains mock-only and never places real calls.

Phase 7 implementation details are in [docs/phase7-completion-report.md](docs/phase7-completion-report.md); the Phase 9 and master-feature reports are historical snapshots. Current emergency workflow scope, validation, migration status, and deployment limitations are recorded in [docs/emergency-operations-implementation-report.md](docs/emergency-operations-implementation-report.md). The dashboard hospital workspace supports request responses and ambulance assignment, and the mobile app supports observational victim assessments and synchronized incident status. No real dispatch, hospital system, or emergency call integration is claimed.

