# Phase 9 Final Security Audit and End-to-End Verification

## Executive result

**Historical audit snapshot:** This report predates the emergency-operations
implementation. Its migration head, feature limitations, test results, and
classification below describe that earlier state, not the current repository.
For current implementation status, pending migrations, validation, and physical
device limitations, see
[docs/emergency-operations-implementation-report.md](emergency-operations-implementation-report.md).

Automated backend, dashboard, and Flutter checks pass. The configured database is at revision `20261219_0009`; migration `20261219_0010` is the repository head and remains pending. Do not run it without explicit approval. A database URL with embedded credentials was found in a tracked file and must be rotated; its historical Git object remains even though the path is staged for removal from the current index.

The project is suitable for a controlled demo only after the exposed database credential is rotated and the required hospital-response migration is explicitly approved and applied. Physical-device detection and live external integrations have not been verified.

## Security findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟠 HIGH | `backend/..env` | 1 | Tracked file contains a non-local PostgreSQL `DATABASE_URL` with embedded credentials. Removing it from the current index does not remove it from Git history. | 8/10 |

The value was not included in this report or command output. The file is staged for removal from the Git index, the local copy is preserved, and `.gitignore` now ignores this filename. Rotate the database credential promptly and review database access logs. Do not assume index removal invalidates the historical credential. No history rewrite or force-push was performed; that requires explicit approval and coordination.

`mobile/android/build-error.txt` was also found tracked. It is generated diagnostic output and is staged for removal from the index; its local copy is preserved and ignored. No additional credential-pattern matches were found in the other scanned tracked text files. The audit did not establish whether the exposed credential is still valid.

Additional security limitations:

- Dashboard JWTs are stored in browser `localStorage`, so an XSS issue could expose them.
- JWT logout does not revoke a stateless token before expiry.
- No real emergency calls, ambulance dispatch, or hospital-system connection is performed. Hospital requests and call records are internal coordination/mock records.
- Remote Git hosting configuration and historical secret purge were not changed.

## Database and migration status

Read-only checks:

| Check | Result |
|---|---|
| `python -m alembic heads` | `20261219_0010` (single repository head) |
| `python -m alembic current` | `20261219_0009` |
| Direct read-only revision/schema probe | Revision `0009`; `users.hospital_id` and `hospital_requests` are absent |
| Migration `20261219_0010` | Pending; not executed |
| Supabase data | Not modified |

Migration `0010` is additive. It adds nullable `users.hospital_id`, role/link constraints, the hospital foreign key, the new `hospital_requests` table, and its indexes. Existing users receive a null hospital link; existing incident, hospital, ambulance, assessment, call, and assignment records are not updated or deleted. The model and `database/schema.sql` align with the migration. Against the current revision, the expected schema delta is the hospital-request table, its two indexes, `users.hospital_id`, and its foreign key. The downgrade refuses to proceed when hospital requests or hospital-role accounts exist.

`python -m alembic check` returned exit code `-1` with “Target database is not up to date” while the database remains at `0009` and repository head is `0010`; this is revision-state validation, not evidence that the migration was applied. See `docs/migration-0010-safety-review.md` for the detailed read-only comparison. The migration is not approved by this audit.

## Test and integration results

| Area | Command/check | Result |
|---|---|---|
| Backend | PowerShell: `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'; python -m pytest -q` | **64 passed**, 2 dependency deprecation warnings |
| Python compilation | `python -m compileall -q app migrations tests` | Passed |
| Dashboard | `npm test` | **9 passed** across 3 test files |
| Dashboard production build | `npm run build` | Passed (`tsc -b` and Vite production build) |
| Flutter static analysis | `flutter analyze` | No issues found |
| Flutter tests | `flutter test` | **51 passed** |
| Backend health | `GET /health`, `GET /api/v1/status` | Both returned HTTP 200; database reported connected |
| Git hygiene | `git diff --check`, `git diff --cached --check`, ignore checks | Passed; both targeted paths are ignored and absent from the current index |
| Migration | `alembic heads`, `alembic current` | Head `0010`, database `0009`; no upgrade or downgrade run |

The additional backend regression test exercises hospital rejection and information-request responses, including dispatcher visibility of the saved response. External integrations are mocked or not invoked in automated tests; tests do not place calls or dispatch vehicles.

## End-to-end demo runbook

### Prerequisites

1. Rotate the exposed database credential and update the local backend environment configuration without sharing or committing it.
2. Verify the intended Supabase target and take an appropriate backup.
3. If demonstrating hospital accounts and requests, obtain explicit approval before applying migration `20261219_0010`. Until approved and applied, hospital account/request routes that depend on the new schema are unavailable. Do not run the migration as part of this audit.
4. Have an existing administrator account, an active hospital record, and verified operational data for any recommendations. Public registration creates an operator account; it does not create an administrator or hospital account.
5. Configure exact dashboard CORS origins and a backend URL reachable from the test phone. Do not use loopback as the phone's backend address.

### Demo sequence

1. Start the backend from `backend`:

   ```powershell
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

   Confirm `/health` and `/api/v1/status` from the workstation. Expose port 8000 only on the trusted demo network.

2. Start the dashboard from `dashboard` after setting its local `VITE_API_BASE_URL` to the workstation's LAN address:

   ```powershell
   npm run dev -- --host 0.0.0.0
   ```

   Sign in with an existing dispatcher account and verify the backend connection indicator.

3. Connect an Android phone to the same trusted network. Start the mobile app with the workstation LAN address:

   ```powershell
   flutter run --dart-define=API_BASE_URL=http://<workstation-lan-ip>:8000
   ```

   Sign in as an operator, grant location permission when prompted, and verify backend/GPS status.

4. On the phone, explicitly start motion monitoring. It is an experimental, rule-based foreground-only detector; it pauses when the app is backgrounded. Do not stage a collision, drop the phone, or treat a test sequence as validated accident detection. If a safe, controlled test triggers the verification countdown, demonstrate the cancel action first; only use a confirmed test report in a controlled environment.

5. For a confirmed test report, follow the app's verification UI and confirm only the clearly identified test event. Verify that the backend acknowledges incident creation before presenting it as submitted, then verify the incident and its server status in the dispatcher queue. Do not contact emergency services.

6. To demonstrate hospital coordination, only after explicit approval and application of migration `0010`, use an administrator account to provision a hospital user for an active hospital through `POST /api/v1/hospitals/{hospital_id}/users`. Sign in as that hospital user, have the dispatcher create a request for the confirmed test incident, and demonstrate acknowledgement and acceptance, rejection, or an information request. Verify the response in dispatcher coordination and mobile status/history.

7. Keep this workflow explicitly simulated/internal: ambulance assignment records do not dispatch a real vehicle; hospital request records do not contact a hospital; mock telephony does not place a phone call. Recommendations depend on verified, current facility/availability data and must not be presented as guaranteed readiness or ETA.

## Remaining manual verification and limitations

- Rotate the exposed database credential and review access logs; credential validity was not tested.
- Decide separately whether to approve a coordinated Git-history cleanup. No history rewrite or force-push was performed.
- Review the migration against the exact target schema and backup immediately before any separately approved deployment.
- Perform physical-device testing of permissions, safe sensor behavior, GPS, countdown, cancellation, confirmation, network interruption, and backend status recovery. No physical device was tested in this audit.
- No authenticated browser end-to-end session was run for dispatcher/hospital roles; role guards and API behavior have automated coverage, but visual/browser workflows remain manual.
- Google Places/Routes credentials and live responses were not verified. Haversine fallback is not equivalent to road distance or travel time.
- Hospital readiness and availability are not independently verified. Hospital recommendation data must come from authorized, current records.
- Hospital request `expires_at` is recorded, but automatic expiry processing was not verified.
- The backend test run emitted two dependency deprecation warnings; they did not fail tests.
- Automated checks do not establish production readiness, service reliability, clinical validity, or emergency-response suitability.

## Changed files and repository state

- `.gitignore` — added ignore rules for the discovered env-like filename and generated diagnostic output.
- `backend/tests/test_phase8_hospital_response.py` — added a regression test for persisted rejection and information-request responses.
- `docs/phase-9-final-audit.md` — this audit report.
- `backend/..env` — staged for removal from the Git index; local file preserved and ignored.
- `mobile/android/build-error.txt` — staged for removal from the Git index; local file preserved and ignored.

No backend application logic, dashboard source, Flutter source, database schema, or migration was modified.

## Final classification

**Ready after listed fixes.** Rotate the exposed credential before sharing or relying on this checkout. Hospital-response demonstration remains conditional on separate explicit approval and application of migration `20261219_0010`. This is not a production-readiness certification.
