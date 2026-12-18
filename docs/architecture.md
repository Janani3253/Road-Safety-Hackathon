# Architecture

## Application components

- **Flutter mobile app** provides secure token persistence, incident reporting/history, and foreground-only motion detection and user-controlled verification. It reads its API base URL from the `API_BASE_URL` Dart define.
- **React dashboard** is a Vite/TypeScript SPA. Its API base URL is provided by `VITE_API_BASE_URL`; it validates saved sessions with `/api/v1/auth/me` and provides live incident/coordination views.
- **FastAPI backend** exposes liveness at `/health`, versioned REST endpoints under `/api/v1`, interactive OpenAPI docs at `/docs`, and an authenticated WebSocket at `/api/v1/ws`.
- **Supabase PostgreSQL** stores the initial extensible table foundation. SQLAlchemy mappings are under `backend/app/models`; Alembic migrations under `backend/migrations` are authoritative. `database/schema.sql` is a PostgreSQL reference schema.

## Communication

The dashboard and mobile app make HTTP requests to the configured backend base URL. Browser requests are restricted by the backend's `CORS_ORIGINS` setting. The mobile app is not subject to browser CORS rules. Android emulators generally reach the host machine through `10.0.2.2`; use the desktop's LAN address on a physical device.

`GET /health` is a process liveness check. `GET /api/v1/status` performs `SELECT 1` against PostgreSQL and returns `503` if the configured database is not reachable. Connections use the `DATABASE_URL` in `backend/.env`, the psycopg driver, and `sslmode=require` for Supabase. This distinction keeps API liveness separate from database readiness.

## Data model

The schema includes `users`, `incidents`, `hospitals`, `ambulances`, `victim_assessments`, `hospital_calls`, `rescue_assignments`, and coordination events. User credentials are represented only by `password_hash`. Incident rows created after Alembic revision `20261219_0008` retain a nullable reporter ID; operators are restricted to incidents they reported, while dispatchers/admins can access all records.

## Phase 2 incident management

Incident and assessment fields are added by an additive Alembic migration. Incident reports are pending verification until explicitly confirmed or cancelled; expiration closes an unconfirmed report without treating it as a confirmed accident. Victim assessments are observational information and require a confirmed, open incident. REST reads and writes are isolated behind SQLAlchemy sessions and lifecycle changes follow the transition map documented in `api-documentation.md`.

## Phase 3 mobile detection prototype

The mobile app monitors user-accelerometer and gyroscope streams only after an explicit start action and only while foregrounded. A configurable, rule-based detector evaluates a short sample window and latches one alert per event. It is an experimental prototype, not an accident-proof or validated detector. GPS is requested only after an alert; only the resulting incident summary and location are sent to the existing incident endpoint.

Emergency verification remains user-controlled: alert cancellation calls the existing cancel route, a help request confirms the pending report, and countdown silence leaves the report pending. The app uses the existing expire route at the server-provided deadline while active and checks again on resume. There is no backend scheduled worker, so reports may require explicit expiration if the mobile process ends before the deadline. Sensor samples and location are not stored in detection history.

Mobile report retries are persisted in an encrypted platform secure-storage outbox and use a stable, per-event `client_request_id`; outbox entries are partitioned by the JWT subject only to isolate local accounts, while the backend remains authoritative for authentication. Backend revision `20261219_0009` provides reporter-scoped uniqueness so an ambiguous network retry cannot create a second incident. After confirmation, mobile users can submit an observational victim assessment through the existing assessment API. Incident history retains server IDs/status and refreshes through the authenticated incident-detail API; it polls status while the emergency screen is active and while history is open. Existing global WebSocket broadcasts are not used for mobile incident status because they are not scoped to the incident owner. Outbox items remain available for explicit user retry after a network or authentication failure.

## Phase 4 rule-based rescue matching

The matching service reads confirmed active incidents, the latest victim assessment (if any), and the existing hospital/ambulance records. The Phase 4 Alembic revision only adds nullable coordinates, ambulance location timestamps, hospital facility/readiness metadata and its freshness timestamp, and optional assessor-reported facility requirements. It does not seed or infer current operational data.

Ambulances are eligible only when status is exactly `available`, both GPS coordinates and a timestamp exist, the location is recent, and the straight-line distance is within the configured maximum. Hospitals must be explicitly active, have readiness marked `ready` or `limited` with a fresh operational-data timestamp, have coordinates, be within the configured distance, and meet any explicitly entered facility requirements. Missing operational/readiness data is excluded or warned about, never presumed available.

Ranking is a configurable deterministic weighted score using Haversine distance, explicit availability/readiness, GPS freshness, and (where specified) facility coverage. Valid Google Routes data contributes estimated road distance and travel-time ordering; missing/malformed provider data falls back to Haversine. Route values are estimates, not live rescue ETAs. Results are suggestions for an authorized dispatcher to verify, not AI/ML decisions.

## Phase 8 hospital coordination

The hospital role is a first-class JWT role, but every hospital user must have `hospital_id` set to an active hospital. Public registration cannot create this role. Hospital routers verify the linked hospital and return only requests for that hospital.

`hospital_requests` is separate from `hospital_calls`: call records remain mock telephony history, while hospital requests represent a dispatcher-approved acceptance/rejection workflow. The unique `(incident_id, hospital_id)` key makes request creation idempotent. Request and incident foreign keys use `RESTRICT`; deletion of users is `SET NULL` where audit actor identity is not required to preserve the audit trail.

Dispatcher dashboards use polling fallback and hospital-scoped WebSocket events. Hospital users receive events only for their hospital ID; dispatchers/admins receive coordination events. Operators remain incident-owner scoped and do not receive private hospital coordination events.

The mobile app polls the existing incident detail and coordination endpoints and displays last synchronized hospital/ambulance states. No hospital acceptance is treated as a successful emergency report confirmation.

## Team boundaries

The `core`, `database`, `models`, `schemas`, `routers`, `services`, and `utils` backend packages provide separate configuration, persistence, API, and domain layers. The dashboard separates pages, layout, shared components, API services, hooks, and types. The mobile app separates screens, shared widgets, core configuration, models, services, and utilities.

Medical diagnosis, maps, telephony, and live rescue coordination remain out of scope. Phase 3 detection and Phase 4 matching are rule-based prototypes, not validated AI.

## Phase 5 rescue coordination

Phase 5 adds a coordination-event record and lightweight coordination fields to the existing rescue assignment and hospital call records. The dashboard is API-backed and polls incident and coordination endpoints every five seconds. It can display an incident GPS location on an OpenStreetMap embed without an API key.

Ambulance assignment and hospital selection require a confirmed active incident, an existing active authorized approval user ID, and explicit resource data. Status changes are recorded in a coordination timeline. The mock telephony adapter records hospital call attempts but never invokes a real provider or phone number. Existing hospital phone fields are used only as contact metadata and are not auto-dialed.

Coordination requires a dispatcher/admin JWT and the recorded actor is derived from the authenticated user, not trusted from the request body. The backend prevents multiple active ambulance assignments per incident and never places real calls or dispatches vehicles.

## Phase 6 authentication and Phase 7 readiness

Public registration always creates an operator. Passwords are bcrypt hashes and inputs are capped at bcrypt's 72 UTF-8 byte limit. Dashboard JWTs currently use `localStorage`; Flutter uses secure storage. JWTs have expiry but no refresh/revocation mechanism. WebSocket JWTs are sent in the negotiated subprotocol, validated against an active database user, and the connection closes at token expiry.

Sensor monitoring remains foreground-only and stops when the mobile app is backgrounded or locked. Hospital and ambulance records have no CRUD/live feed, several dashboard navigation pages remain placeholders, and the mobile app has no assessment or matching screens. Google credentials/live quota behavior and device-level background monitoring have not been verified. See the Phase 7 completion report for the full verified/limited/unverified matrix.

