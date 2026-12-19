# Emergency Operations Implementation Report

## Result

The requested server escalation, consent-gated SMS outbox, automatic hospital
request creation, hospital response/ambulance assignment, and Android
foreground-service monitoring are implemented in the repository. This is a
prototype implementation, not a production or emergency-response readiness
certification.

The latest read-only Alembic check reported repository head and configured
database revision `20261219_0012`. No migration was executed during this
validation pass, and no Supabase records were changed. This observation applies
only to the configured database at check time; verify the revision separately
for every deployment target.

## Implemented workflows

### Server-side incident escalation

- Verification deadline is fixed at 60 seconds.
- A backend lifespan worker polls pending incidents, using row locks and
  `SKIP LOCKED` to avoid concurrent duplicate handling.
- Due incidents are confirmed as automatic escalations, recorded with
  `auto_escalated_at` and a coordination event, then queued for hospital
  matching and eligible emergency-contact SMS in the same transaction.
- Manual confirmation before the deadline uses the same follow-up path.
- Repeated processing is idempotent. A client countdown or network failure
  cannot itself confirm an incident.
- Mobile history, the active incident card, and dashboard summaries distinguish
  automatic escalation from user confirmation.

The worker runs within the API process and requires the database to be
configured. If all API processes are unavailable at the deadline, processing
resumes after a process starts again; a separately supervised worker and
operational monitoring are recommended before production use.

### Emergency-contact SMS

- SMS records are created only when the reporter has explicitly consented and
  has an emergency-contact phone number.
- The default provider is `mock`. Twilio submission requires server-side
  configuration, including `SMS_PROVIDER=twilio`, account credentials, sender
  number, and an externally reachable `SMS_WEBHOOK_BASE_URL`.
- Delivery records distinguish queued, submitted, delivered, failed, suppressed,
  not-configured, and unknown outcomes. Provider acceptance is not reported as
  delivery; a signature-validated callback is required to mark delivery.
- Ambiguous network outcomes are not blindly retried, avoiding duplicate
  emergency messages.
- Tests mock provider HTTP. No real SMS or emergency call was sent or placed.

### Hospital requests and ambulance assignment

- Manual and automatic confirmation can create idempotent requests for up to
  three candidates from the existing matching service.
- Automatic candidates must be administrator-verified, active, linked to an
  active hospital account, within configured matching limits, and have fresh
  operational data. The hospital must confirm current availability.
- Hospital users can acknowledge and accept, reject, or request information
  for requests scoped to their linked hospital.
- After acceptance, a hospital user can assign an available ambulance belonging
  to that hospital. The assignment and related statuses are persisted and
  authorization-checked.
- These are internal coordination records only; no hospital phone call or
  physical ambulance dispatch occurs.
- The mobile incident card shows a coordinate schematic only when the backend
  explicitly marks tracking as DEMO. It does not claim a live map, GPS feed, or
  ETA; live ambulance tracking requires an actual ambulance telemetry
  integration.
- Approving a hospital application activates its account but does not enable
  automatic matching; matching verification remains a separate admin action.
- Existing hospitals default to unverified after migration and require an
  administrator's independent review before automatic matching can use them.

### Android motion monitoring

- Monitoring opt-in is persisted. Android uses a foreground service with an
  ongoing notification, accelerometer/gyroscope sampling, background location,
  and a partial wake lock. The user can stop it in the app or notification.
- Background reports use a stable client request ID and are submitted only
  when the encrypted session token is available and the configured backend URL
  is trusted HTTPS. The native uploader intentionally rejects plain HTTP. If
  HTTPS is unavailable, the detection is reconciled when the app reopens and
  uses the Flutter API client.
- Safe cancellation marks any in-flight native submission for server
  reconciliation, preventing a delayed POST from silently leaving a pending
  incident eligible for automatic escalation.
- A boot receiver attempts to resume previously opted-in monitoring. Android
  force-stop, OEM battery policies, revoked permissions, and OS scheduling
  restrictions can still stop or defer monitoring; boot and locked-screen
  behavior has not been physically verified.
- The detector remains experimental and rule-based. iOS and unsupported
  platforms remain foreground-only.

## Validation

| Check | Result |
|---|---|
| Backend full test suite | 94 passed; 2 dependency deprecation warnings |
| Python syntax checks | Pylance syntax checks passed for the changed hospital service and focused tests |
| Dashboard tests | 14 passed across 3 test files |
| Dashboard production build | `npm run build` passed |
| Flutter analysis | `flutter analyze` reported no issues |
| Flutter tests | 69 passed |
| Android debug build | `gradlew.bat assembleDebug` passed |
| Alembic repository head | `20261219_0012` (single head) |
| Configured database current | `20261219_0012` (read-only check) |
| Migration or database writes in this validation pass | None |
| Real SMS / emergency call | None sent or placed |
| Physical-device sensor/background test | Not performed |

The backend tests use isolated SQLite test databases. The Twilio submission and
callback tests use mocked provider requests and test credentials only. The
offline SQL rendering noted in the previous implementation report generated
SQL without executing it or modifying Supabase.

The backend suite was run with pytest plugin auto-discovery disabled because
the machine-wide `web3` pytest plugin fails to import `ContractName` from the
installed `eth_typing` package. This did not require a repository dependency
change; all repository tests still ran.

## Safe demonstration steps

The automated workflow demonstration uses disposable in-memory SQLite fixtures
and does not create incidents or resource rows in Supabase:

```powershell
cd backend
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
python -m pytest tests/test_emergency_operations.py tests/test_phase8_hospital_response.py -q
cd ..\mobile
flutter test test/emergency_workflow_test.dart test/background_motion_service_test.dart
cd ..\dashboard
npm test -- --run
```

These tests verify deadline handling, cancellation, confirmation, mock
notification status, matching, hospital acceptance, ambulance allocation, and
DEMO tracking with isolated test data. They are not a physical-device or
live-Supabase demonstration. An interactive device run requires a trusted
HTTPS backend URL; the current HTTP LAN URL is intentionally rejected by the
native background uploader. Use a separate disposable local database and
explicitly approved DEMO fixtures for any UI walkthrough—do not seed Supabase.

## Configuration and remaining verification

Before deploying the backend:

1. Recheck the migration revision for each deployment target and ensure it
   matches the backend code. No migration was applied during this validation.
2. Keep SMS in mock mode unless the organization has explicitly authorized and
   configured Twilio, verified
   callback reachability/signatures, and approved the message content and
   consent process. Validate callbacks in a provider test environment before
   any controlled live test.
3. Configure and monitor the API worker. The worker currently shares API
   process availability; process downtime delays deadline handling.
4. Have an administrator independently verify hospitals and ensure recent
   operations data and linked hospital users exist. Matching data is not proof
   of live capacity.
5. To enable native background reporting, configure a publicly trusted HTTPS
   backend URL and grant Android background location permission. The current
   plain-HTTP LAN URL cannot be used by the native uploader; do not weaken TLS
   validation. Test notification permission, service stop/restart, reboot,
   locked-screen sampling, battery use, sensors, and OEM limits on target
   physical devices. No physical-device behavior is certified.

No live provider, hospital, or ambulance integration is claimed. This work is
not production-ready and must not be used as a substitute for emergency
services or professional emergency coordination.
