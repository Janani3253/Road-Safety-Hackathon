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

Install backend dependencies, apply the initial migration, then start the API:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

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

The latest read-only check of the database configured for this workspace reported current revision `20261219_0009`; the repository head is `20261219_0010`. Migration `20261219_0010_hospital_response` is prepared but has not been applied, and `alembic check` exits non-zero until the database is upgraded because the target revision is behind. Recheck the intended target immediately before deployment, and apply migrations only after explicit review and approval.

```powershell
cd backend
python -m alembic upgrade head
```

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

Each ambulance and hospital scoring weight group must total 100. Populate operational coordinates, GPS timestamps, hospital readiness/facilities, and their update timestamp only from verified data sources. The API does not include CRUD or a live feed for these resources, and no demo availability is seeded.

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

The mobile app asks the user to start motion monitoring; accelerometer and gyroscope readings are analyzed on-device only while the app is in the foreground. GPS permission and a one-time location fix are requested only after a detection. Android location permissions and iOS `When In Use` location text are configured in the platform projects. A possible detection is a rule-based prototype signal, not proof of an accident. No raw sensor samples are uploaded or retained in recent history.

Thresholds and sampling can be set at build/run time (defaults shown):

```powershell
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000 `
  --dart-define=SENSOR_SAMPLE_INTERVAL_MS=100 `
  --dart-define=ACCIDENT_IMPACT_THRESHOLD=24 `
  --dart-define=ACCIDENT_COMBINED_ACCEL_THRESHOLD=12 `
  --dart-define=ACCIDENT_ROTATION_THRESHOLD=3 `
  --dart-define=EMERGENCY_COUNTDOWN_SECONDS=30
```

The mobile app reuses `POST /api/v1/incidents` and the existing verification routes. It creates a pending report when it has permission to obtain a GPS fix; only the user's “Request Emergency Help” action confirms it. Cancel sends the existing cancel request when a server incident was created. Countdown silence remains pending and is never confirmed. The client calls the existing expire route at the backend-provided deadline while the app process is active and checks again on resume. The backend currently has no independent scheduled expiration worker, so a report may remain pending if the app is terminated before that deadline; an operator/workflow must then invoke the existing expire endpoint.

The mobile app stores access tokens with platform secure storage and validates restored sessions through `/api/v1/auth/me`. Sensor monitoring is foreground-only and stops when the app is backgrounded or locked; reliable background detection would require a separately designed Android foreground service, notification, permissions, and device testing.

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

Phase 8 adds a hospital role and an authenticated hospital operations portal. Hospital accounts must be provisioned by an administrator and linked to exactly one active hospital. Public registration still creates operator accounts only.

Dispatcher-approved hospital requests are stored separately from the existing mock telephony records. A hospital must acknowledge receipt and submit an accepted, rejected, or information-requested response. The dashboard and mobile app display those backend states only; no real hospital call or emergency dispatch is made.

Alembic revision `20261219_0010_hospital_response` is prepared but has not been executed. It adds nullable `users.hospital_id`, the `hospital` role constraint, and the `hospital_requests` table. Apply it only after controlled migration review and approval for the intended Supabase target:

```powershell
cd backend
python -m alembic heads
python -m alembic current
python -m alembic upgrade head
```

Do not run the upgrade against Supabase without explicit approval. No migration or database record change was performed during implementation.

Only these operational fields are configurable: emergency department readiness and an explicit facility list. Bed counts, ICU capacity, live ETA, and trauma readiness are not inferred or fabricated.

## Phase boundaries

Phase 2 provides incident reporting, verification, lifecycle updates, and observational victim assessments through the backend REST API. Phase 3 adds opt-in, rule-based mobile motion detection and a user-controlled emergency verification screen; it is not scientifically validated and may miss or falsely flag events. Phase 4 adds rule-based ambulance and hospital recommendations from explicitly stored matching data. Recommendations are not AI/ML, do not dispatch or book services, and require human verification.

Phase 5 adds API-backed incident details, ambulance/hospital recommendations, human-approved coordination, rescue progress history, and mock-only hospital communication. Only dispatchers/admins may perform coordination, and the server binds action attribution to the authenticated user. No real ambulance dispatch or hospital call occurs.

Phase 6 adds operator registration, JWT authentication, role authorization, dashboard session validation, and persistent Flutter sessions. Public registration always creates an operator. Dashboard JWTs currently use `localStorage`; Flutter uses secure storage. JWTs are stateless: logout clears the client token but cannot revoke a copied token before expiry, and there is no refresh-token or revocation mechanism.

## Phase 7 readiness and deployment

The backend Docker image runs as a non-root user and has an HTTP liveness health check. `docker-compose.yml` reads `backend\.env`; it does not automatically migrate the database. Start it with `docker compose up --build` only after configuring the environment. Review migrations and run `python -m alembic upgrade head` as a separate, controlled operation.

Google Places discovery and Google Routes are optional, server-side adapters configured with `GOOGLE_PLACES_API_KEY` / `GOOGLE_ROUTES_API_KEY` (or the configured Maps key fallback). Keys must not use `VITE_` names or be bundled into the dashboard. Provider results are not hospital readiness or live ambulance ETA. Live Google credentials and quota behavior have not been verified. Telephony remains mock-only and never places real calls.

Phase 7 implementation details are in [docs/phase7-completion-report.md](docs/phase7-completion-report.md); the latest cross-project inventory, test results, security findings, and blockers are in [docs/final-project-audit-report.md](docs/final-project-audit-report.md). The dashboard's ambulance, hospital, and rescue-history navigation pages remain placeholders; operational resource CRUD and feeds are not implemented. Mobile currently has incident reporting/history and sensor/verification workflows but no victim-assessment or matching recommendation screens.

