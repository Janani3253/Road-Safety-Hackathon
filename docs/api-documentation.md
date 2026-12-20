# API documentation

Base URL for local development: `http://127.0.0.1:8000`

Database readiness is checked against Supabase PostgreSQL using `DATABASE_URL` from `backend/.env`. The SQLAlchemy connection uses the psycopg driver and requires SSL.

Interactive Swagger UI and OpenAPI schema are served at `/docs` and `/openapi.json`; ReDoc is at `/redoc`.

## REST endpoints

### `GET /health`

Liveness-only endpoint; it does not query the database.

```json
{"status": "ok"}
```

### `GET /api/v1/status`

Checks API and Supabase PostgreSQL readiness by executing `SELECT 1`.

```json
{"status": "ok", "database": "connected"}
```

Returns HTTP `503` and a descriptive error if the database cannot be reached.

### `POST /api/v1/incidents`

Creates an accident report with pending verification. Coordinates are required and range-checked. Verification deadline is 60 seconds after creation. The backend worker, not the mobile countdown, is authoritative for deadline handling.

```json
{
  "latitude": 12.9716,
  "longitude": 77.5946,
  "location_description": "MG Road, Bengaluru",
  "accident_type": "vehicle_collision",
  "victim_count": 2,
  "detection_source": "manual_report",
  "severity": "high",
  "notes": "Caller report"
}
```

Returns `201 Created` with an incident object. New incidents start with `status: "verification_pending"` and `verification_status: "pending"`.

The mobile Phase 3 prototype reuses this route with `detection_source: "mobile_sensor"` and GPS coordinates obtained after a detection. It does not infer an accident type, severity, or victim count. The current schema's defaults apply when those optional fields are omitted.

Mobile retries may include an optional `client_request_id` (1–100 characters, limited to letters, digits, `.`, `_`, `:`, and `-`). For authenticated reports, the backend scopes this key to the reporting user and returns the existing incident when a request is repeated. The key is a retry-safety mechanism, not authorization. Alembic revision `20261219_0009` adds the nullable column and unique constraint; apply it before deploying a mobile client that sends the field.

```json
{
  "latitude": 12.9716,
  "longitude": 77.5946,
  "detection_source": "mobile_sensor",
  "notes": "Rule-based sensor event summary and prototype confidence"
}
```

Example response:

```json
{
  "id": 101,
  "status": "verification_pending",
  "latitude": 12.9716,
  "longitude": 77.5946,
  "location_description": "MG Road, Bengaluru",
  "accident_type": "vehicle_collision",
  "victim_count": 2,
  "reported_at": "2026-12-16T16:30:00Z",
  "detection_source": "manual_report",
  "verification_status": "pending",
  "verification_expires_at": "2026-12-16T16:31:00Z",
  "verified_at": null,
  "verification_expired_at": null,
  "auto_escalated_at": null,
  "cancelled_at": null,
  "severity": "high",
  "notes": "Caller report",
  "created_at": "2026-12-16T16:30:00Z",
  "updated_at": "2026-12-16T16:30:00Z"
}
```

### `GET /api/v1/incidents`

Returns a paginated `{ "items": [...], "total": n, "limit": n, "offset": n }` response. Optional query parameters: `status`, `severity`, `limit` (1–100, default 50), and `offset` (default 0).
Only dispatchers and admins can list all incidents. Operators can read and verify only incidents they reported; unknown or unowned legacy incidents return `404` to operators.

### `GET /api/v1/incidents/{incident_id}`

Returns one incident, `404` if absent, or `422` for a non-positive ID.

### `PATCH /api/v1/incidents/{incident_id}`

Updates supplied incident details (coordinates, location, accident type, victim count, detection source, severity, or notes). This endpoint does not change lifecycle or verification states.

```json
{"location_description": "Updated address", "severity": "critical"}
```

### `PATCH /api/v1/incidents/{incident_id}/status`

Advances an incident along the permitted lifecycle:

`reported → verification_pending → verified → assessment_completed → ambulance_assigned → hospital_assigned → rescue_in_progress → completed`

Cancellation is allowed from active states. Invalid transitions return `409 Conflict`; unknown status values return `422`. `verified` is reached through the confirmation endpoint, and `assessment_completed` requires an assessment.

```json
{"status": "ambulance_assigned"}
```

### Verification

- `POST /api/v1/incidents/{incident_id}/confirm` confirms a pending report before the 60-second verification deadline and sets `verified_at`.
- `POST /api/v1/incidents/{incident_id}/cancel` cancels a pending false alarm before the deadline. The server deadline wins if cancellation arrives after it.
- `POST /api/v1/incidents/{incident_id}/expire` is a compatibility endpoint that triggers server deadline processing when due; a due pending report is automatically escalated and receives `auto_escalated_at`. It is not marked expired or silently cancelled.

For mobile sensor alerts, the app requests explicit user confirmation before calling `/confirm`. A separate database-backed backend worker polls for due pending incidents, locks eligible rows, and escalates them once independent of the client countdown. A server-side automatic escalation is distinguishable from a user-confirmed incident through `auto_escalated_at`; it is not a human assessment or proof of dispatch.

### Victim assessments

- `POST /api/v1/incidents/{incident_id}/assessments` records victim counts and observational information for a confirmed, open incident; returns `201`.
- `GET /api/v1/incidents/{incident_id}/assessments` lists its assessment records.

```json
{
  "total_victim_count": 2,
  "conscious_victim_count": 1,
  "unconscious_victim_count": 1,
  "visible_injuries": "Injuries reported by responder",
  "observations": "One victim not yet assessed",
  "priority": "high"
}
```

Counts must be non-negative, and conscious plus unconscious counts cannot exceed total. Assessment fields are for information collection only; the system does not generate medical diagnoses or treatment advice. Recording an assessment updates the incident victim count.

### Emergency-contact SMS status

The backend creates an SMS delivery record after manual or automatic confirmation only when the reporter has explicitly consented and has a stored emergency-contact number. Delivery records can be read by the incident reporter, a dispatcher, or an administrator:

- `GET /api/v1/sms/incidents/{incident_id}/deliveries`
- `POST /api/v1/sms/webhooks/twilio/{delivery_id}` (provider callback; signature validated)

Twilio submission is disabled unless `SMS_PROVIDER=twilio`, server-side Twilio credentials, a sender number, and the externally reachable `SMS_WEBHOOK_BASE_URL` are configured. `submitted` means the provider accepted the request; only a valid callback may mark it `delivered`. Missing consent/contact or provider configuration is recorded as suppressed/not configured. Tests mock provider HTTP and do not send real messages.

An assessor may optionally provide `required_facilities` as logistical facility identifiers (for example `["trauma_center"]`). This is explicitly reported matching input, not a medical diagnosis or an inferred treatment need. Existing assessments with no value remain valid.

`accident_type` may also be supplied as an optional short observational description. It updates the associated incident's existing `accident_type` field; it does not add a duplicate assessment field. Mobile clients derive the unknown/not-yet-assessed count as `total_victim_count - conscious_victim_count - unconscious_victim_count`; the API stores only the total, conscious, and unconscious counts.

### Phase 4 recommendations

All recommendation endpoints require an incident with `verification_status: "confirmed"` and an active lifecycle status (`verified`, `assessment_completed`, `ambulance_assigned`, `hospital_assigned`, or `rescue_in_progress`). Missing incidents return `404`; unconfirmed, cancelled, expired, or completed incidents return `409`. The optional `limit` query parameter accepts 1–50 (default 10).

- `GET /api/v1/incidents/{incident_id}/ambulance-recommendations`
- `GET /api/v1/incidents/{incident_id}/hospital-recommendations`
- `GET /api/v1/incidents/{incident_id}/rescue-recommendations`

The first two return `recommendations`, `excluded_candidates`, warnings, and a dispatcher-review disclaimer. The combined endpoint returns ambulance and hospital recommendation arrays and separate exclusion lists.

Ambulances rank only when their stored status is explicitly `available`, GPS coordinates and timestamp are present and fresh, and they are within the configured straight-line distance. The default score weights are availability 25%, distance 65%, and location freshness 10%; default GPS freshness and distance limits are 15 minutes and 100 km.

Hospitals rank only when their record is explicitly active, emergency-department status is `ready` or `limited` with an operational-data timestamp no older than the configured maximum, location is known, and they are within the configured straight-line distance. When the latest assessment specifies required facilities, those facilities must all be explicitly listed at the hospital. Default score weights are distance 50%, readiness 30%, and facilities 20%; default distance and operational-data age limits are 150 km and 60 minutes. Missing assessments and unknown facility data are surfaced in warnings.

Example combined response (values are illustrative response shape only, not live service data):

```json
{
  "incident_id": 101,
  "incident_status": "assessment_completed",
  "assessment_id": 5,
  "ambulance_recommendations": [],
  "hospital_recommendations": [],
  "excluded_ambulances": [],
  "excluded_hospitals": [],
  "warnings": [
    "No victim assessment is recorded; matching uses incident data only and does not infer clinical needs."
  ],
  "disclaimer": "Prototype rule-based recommendations only. Verify current availability and suitability with an authorized emergency dispatcher; this system does not dispatch, contact, or book services.",
  "generated_at": "2026-12-17T06:00:00Z"
}
```

Straight-line Haversine distance remains the safety eligibility bound. Valid Google Routes data contributes estimated road distance to the score. If all eligible candidates have a valid route time, estimated drive time is the primary ordering; when route results are mixed, score ordering is retained and available drive time is a tie-breaker. Missing or invalid route data falls back to Haversine; route estimates are not live ambulance ETAs. Patient capacity, bed availability, staffing, live occupancy, and real-time GPS feeds are not configured and are not fabricated. Candidate data must be explicitly maintained in the database; no demo availability is seeded.

## WebSocket

Connect to `ws://127.0.0.1:8000/api/v1/ws` using the `Sec-WebSocket-Protocol` value `bearer.<access_token>`. Tokens in query strings are rejected to avoid URL/log exposure. Missing, invalid, expired, inactive-user, or stale-role tokens are rejected; established connections close at token expiry. The connection accepts text frames and echoes each received text frame. Authenticated coordination events are broadcast, but not every incident lifecycle/assessment update is currently broadcast; dashboard polling remains the fallback.

## Phase 8 hospital response APIs

Hospital accounts are created only by administrators:

- `POST /api/v1/hospitals/{hospital_id}/users`
- `GET /api/v1/hospitals/me`
- `PATCH /api/v1/hospitals/me/operations`
- `GET /api/v1/hospitals/me/requests`
- `POST /api/v1/hospitals/me/requests/{request_id}/acknowledge`
- `POST /api/v1/hospitals/me/requests/{request_id}/response`
- `POST /api/v1/hospitals/me/requests/{request_id}/ambulance`
- `POST /api/v1/hospitals/me/demo-ambulances`
- `POST /api/v1/hospitals/me/requests/{request_id}/demo-tracking/step`

Dispatcher/admin coordination adds:

- `POST /api/v1/incidents/{incident_id}/hospital-requests`
- `POST /api/v1/incidents/{incident_id}/hospital-requests/{request_id}/cancel`
- `GET /api/v1/incidents/{incident_id}/coordination` (includes `hospital_requests`)

Request creation is idempotent per incident and hospital. It requires a confirmed, active incident and is available only to dispatchers/admins. Hospital responses require an authenticated hospital user linked to the addressed hospital. Rejected responses require `response_reason`; information requests require `information_request`. Acceptance requires prior acknowledgment and prevents duplicate/conflicting response updates.

On manual or automatic incident confirmation, the backend may create requests for up to three eligible hospitals using current matching data. A candidate must be active, administrator-verified, have a linked active hospital account, fresh operational data, and meet the existing distance/facility filters. The request asks the hospital to confirm current availability; it does not place a phone call. A hospital user may assign only an available ambulance owned by that hospital to its accepted request. The assignment is persisted and authorization-checked; it does not dispatch a real vehicle.

The two `demo-*` endpoints require `DEMO_MODE_ENABLED=true`, a hospital name
beginning `DEMO ONLY -`, a vehicle number beginning `DEMO-`, and a request
created for an incident marked `[DEMO ONLY]`. The ambulance creation request
accepts a synthetic `vehicle_number`, `latitude`, and `longitude`. A tracking
step requires an accepted request with an assigned DEMO vehicle and coordinates
for both vehicle and incident. It persists one simulated coordinate update and
assignment status, moving at most 1 km directly toward the incident per request
until the vehicle is marked arrived. This is a clearly labelled direct-line
simulation—not live GPS, road routing, ETA, or dispatch—and should only be
enabled against an isolated demo database. The regular hospital request
response includes DEMO-only tracking fields when applicable; otherwise those
fields are null/false.

Example hospital response:

```json
{
  "decision": "accepted"
}
```

Hospital request states are `pending`, `accepted`, `rejected`, `information_requested`, `expired`, and `cancelled`. `delivered_at` is set only after an authenticated hospital acknowledgment, not when a request row is created.

## Browser access

The development CORS defaults allow `http://localhost:54092`, `http://localhost:5173`, and `http://127.0.0.1:5173`. Set the comma-separated `CORS_ORIGINS` in `backend/.env` to the exact origins used by your deployment. Origins are explicit; do not use wildcard origins with credentials.

## Rescue coordination

All coordination actions require a valid authenticated dispatcher or admin token and a confirmed, active incident. The required `approved_by_user_id` must equal the authenticated account ID; the server records the authenticated actor rather than trusting client-supplied attribution.

- `GET /api/v1/incidents/{incident_id}/coordination`
- `POST /api/v1/incidents/{incident_id}/ambulance-assignments`
- `POST /api/v1/incidents/{incident_id}/hospital-selection`
- `POST /api/v1/incidents/{incident_id}/hospital-calls`
- `PATCH /api/v1/incidents/{incident_id}/hospital-calls/{call_id}`
- `PATCH /api/v1/incidents/{incident_id}/rescue-progress/{assignment_id}`

The coordination overview returns rescue assignments, hospital-call records, and a timestamped coordination timeline.

Hospital call creation uses a mock telephony adapter. It records `initiated` or `unavailable` status and never places a real call. Subsequent status updates may record `answered`, `failed`, or `unavailable` responses for testing and future provider integration.

Example ambulance assignment request:

```json
{
  "ambulance_id": 12,
  "approved_by_user_id": 3,
  "notes": "Dispatcher-approved ambulance assignment"
}
```

Example mock hospital-call request:

```json
{
  "hospital_id": 8,
  "approved_by_user_id": 3,
  "notes": "Mock communication attempt"
}
```

No real ambulance is dispatched and no real hospital is contacted by phone automatically. The dashboard refreshes incident and coordination data every five seconds and displays only persisted backend status.

## Phase 6 authentication

Registration: `POST /api/v1/auth/register`

Login: `POST /api/v1/auth/login`

Current user: `GET /api/v1/auth/me`

Logout: `POST /api/v1/auth/logout`

### One-time first-admin bootstrap

`POST /api/v1/auth/bootstrap-admin` creates the first active administrator only
when `ADMIN_BOOTSTRAP_KEY` is configured and no active administrator exists.
Send the configured value in the `X-Admin-Bootstrap-Key` header:

```json
{
  "full_name": "Administrator Name",
  "email": "admin@example.com",
  "password": "<strong unique password>"
}
```

The password uses the existing registration policy (12–128 characters,
uppercase, lowercase, number, symbol, and no more than 72 UTF-8 bytes). A
successful request returns `201` with the public user fields only; it does not
return a password, password hash, or token. An existing account using that
email or an already active administrator results in `409`. Invalid bootstrap
credentials return `403`, and the route returns `404` when bootstrap is
disabled. PostgreSQL transaction advisory locking prevents concurrent
first-admin creation. After successful setup, remove `ADMIN_BOOTSTRAP_KEY` from
the backend environment and restart the service; public registration continues
to create operator accounts only.

Send `Authorization: Bearer <access_token>` for protected incident, assessment, matching, map, coordination, and sensitive verification endpoints. JWT roles are `operator`, `dispatcher`, `admin`, and `hospital`. Dispatcher/admin assignment, hospital selection, and rescue progress use dispatcher routes; hospital users are scoped to their linked hospital's request and ambulance-assignment operations. Mobile account confirmation/cancellation is available to operator accounts.

Mobile registration requires `full_name`, E.164 `phone_number`, `email`, `password`, `emergency_contact_name`, E.164 `emergency_contact_phone`, and the explicit `emergency_contact_consent` choice. Public registration always creates an `operator`; any client-supplied role is ignored. The registration response and `/auth/me` deliberately omit phone and emergency-contact values. SMS sending is disabled by default; when configured, explicit consent is checked both when queuing and immediately before submission. Passwords are stored as hashes, not plaintext.

Hospital applicants submit `POST /api/v1/hospitals/applications`. The endpoint creates only a `pending_verification` application; it does not create an active hospital or login account. An administrator may list applications with `GET /api/v1/hospitals/applications`, approve with `POST /api/v1/hospitals/applications/{application_id}/approve`, or reject with `POST /api/v1/hospitals/applications/{application_id}/reject` and a review reason. Approval creates one hospital-linked account and clears the stored application password hash. Submitted license, readiness, facilities, coordinates, and ambulance counts are applicant-provided and require independent verification; reported ambulance counts are not dispatchable vehicle inventory.

Incident creation stores the authenticated reporter. Operator access to incident detail, assessment, recommendation, confirmation, cancellation, and expiration endpoints is limited to that reporter. Dispatchers/admins can access all incident records. Alembic revision `20261219_0008` adds a nullable reporter foreign key and index; pre-existing incidents remain unowned and are available only to dispatchers/admins until separately reconciled. The last read-only database check reported revision `20261219_0010`; repository revisions `20261219_0011` and `20261219_0012` remain unapplied and require separate review and explicit approval.

The mobile app stores the access token with platform secure storage. On launch it calls `/auth/me`; valid sessions go directly to Home, and 401/403 responses clear the saved token. A network error retains the token and offers retry or sign-in. Logout clears local secure storage. Applying Alembic revision `20261218_0007` adds nullable user contact columns without resetting existing records. Supabase TLS and managed database encryption-at-rest apply; application-layer encryption of contact fields is not configured.

The dashboard also validates its saved token with `/auth/me` at startup and displays coordination controls only for dispatcher/admin users. Dashboard tokens currently use browser `localStorage`; this remains an XSS exposure risk. Logout clears the browser token but does not revoke a stateless JWT before its expiry.

Password inputs are limited to bcrypt's 72 UTF-8 byte limit. Older accounts created with longer passwords may have legacy bcrypt truncation behavior and should undergo a credential reset before production.

## External map services

Google Places discovery uses the server-side `GOOGLE_PLACES_API_KEY`; Google Routes uses `GOOGLE_ROUTES_API_KEY` or the server-side Maps key fallback. Never expose these through `VITE_` variables. Places search results are discovery records only: phone numbers are not fetched, no readiness is verified, and discoveries are not automatically written to the operational hospital table. Routes calls are optional; timeout, provider errors, or malformed responses fall back to Haversine distance. No live provider credentials or quota behavior have been verified.

