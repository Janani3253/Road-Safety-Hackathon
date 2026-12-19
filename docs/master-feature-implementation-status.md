# RescuePulse-AI Master Feature Implementation Status

> **Historical snapshot:** This document records the earlier hospital-onboarding
> implementation only. Its “not implemented” list, migration head, and test
> results are superseded by the current
> [Emergency Operations Implementation Report](emergency-operations-implementation-report.md).

## Result

**The requested master implementation is not complete.** This change implements hospital application intake and administrator approval across the backend, mobile registration flow, and dashboard. It does not claim that automatic emergency escalation, emergency-contact delivery, automatic hospital dispatch, or continuous Android background monitoring works.

The configured Supabase database was read-only checked at revision `20261219_0010`; repository head is now `20261219_0011`. Revision `0011` was generated and validated offline only. It has **not** been applied. Do not deploy the changed backend against revision `0010`: the new ORM mapping for `users.emergency_contact_consent` requires migration `0011`.

## Implemented and tested

### User onboarding

- The mobile welcome flow now offers user registration, hospital application, or existing-account sign-in.
- Existing user fields and user-only role assignment remain intact.
- User registration records an explicit `emergency_contact_consent` boolean; it defaults to false when omitted.
- The UI states that SMS is not currently sent, regardless of consent.

### Hospital application and verification gate

- Mobile users can submit hospital name, optional license ID, address, city/state/postal code, contact numbers, administrator identity, email/password, optional GPS coordinates, facilities, readiness, and a self-reported ambulance count.
- GPS can be requested through the existing location service. Coordinates are optional but must be supplied as a pair.
- Submission creates only a `pending_verification` application. It does not create an account or a hospital record.
- Only an administrator can list, approve, or reject applications.
- Approval atomically creates the hospital record and hospital-scoped user, records the reviewer/time, and clears the stored application password hash.
- Rejection records a reason and clears the stored application password hash.
- Hospital application data is not exposed by public endpoints. Password hashes are not included in response schemas.
- Applicant-reported facilities/readiness/location/ambulance count are explicitly labeled unverified. Reported counts do not create ambulance inventory or imply dispatchable vehicles.
- The dashboard login role guard sends hospital accounts to the existing dedicated hospital workspace.

### Persistence

- Added Alembic revision `20261219_0011_hospital_onboarding`, with parent `20261219_0010`.
- Updated SQLAlchemy models and `database/schema.sql`.
- The downgrade refuses to discard application, consent, or hospital registration data.

## Not implemented / blocked

1. **Server-side 60-second auto-escalation:** The existing behavior is unchanged. The mobile countdown can mark the report unanswered, but the backend expiration behavior currently changes a pending incident to expired/cancelled; it does not automatically confirm or escalate it. There is no database-backed scheduled worker.
2. **Emergency-contact notifications:** Consent is persisted, but no SMS provider or delivery ledger exists. No SMS or call was sent. The existing telephony adapter remains mock-only.
3. **Automatic hospital matching/request creation:** Matching recommendations exist, and hospital requests are currently dispatcher-created. Timeout/manual confirmation does not automatically create hospital requests or send alerts.
4. **Hospital ambulance assignment:** No hospital-scoped ambulance management/assignment workflow was added. Existing dispatch coordination must not be interpreted as physical dispatch.
5. **Continuous Android monitoring:** Sensor subscriptions remain foreground-only and stop when the app is backgrounded. No native Android foreground service, persistent monitoring notification, reboot recovery, or service stop action was added.
6. **Hospital registration verification evidence:** The application form collects claimed information, but does not independently validate licenses, email ownership, or hospital identity. Administrator approval must be an actual human review.
7. **Physical-device or live provider verification:** No Android device, SMS provider, hospital system, or ambulance system was tested.
8. **Database deployment:** Migration `0011` is pending and requires explicit approval. The deployed backend must not be updated ahead of that schema.

Because these gaps cover the central emergency workflows, the full requested workflows A–F are not all complete. This is not a production or emergency-response readiness certification.

## Changed files

- `README.md`
- `database/schema.sql`
- `docs/api-documentation.md`
- `backend/app/models/__init__.py`
- `backend/app/models/hospital.py`
- `backend/app/models/hospital_application.py` (new)
- `backend/app/models/user.py`
- `backend/app/routers/auth.py`
- `backend/app/routers/hospitals.py`
- `backend/app/schemas/auth.py`
- `backend/app/schemas/hospitals.py`
- `backend/migrations/versions/20261219_0011_hospital_onboarding.py` (new)
- `backend/tests/test_phase6_auth.py`
- `backend/tests/test_phase8_hospital_response.py`
- `dashboard/src/main.tsx`
- `dashboard/src/pages/HospitalAccountsPage.tsx`
- `dashboard/src/pages/HospitalOperationsPage.tsx`
- `dashboard/src/services/api.ts`
- `dashboard/src/services/api.test.ts`
- `dashboard/src/styles.css`
- `dashboard/src/types/api.ts`
- `mobile/lib/screens/auth_screen.dart`
- `mobile/lib/screens/hospital_registration_screen.dart` (new)
- `mobile/lib/screens/registration_choice_screen.dart` (new)
- `mobile/lib/screens/welcome_screen.dart`
- `mobile/lib/services/auth_service.dart`
- `mobile/test/auth_service_test.dart`
- `mobile/test/registration_choice_screen_test.dart` (new)

No Supabase records were changed. No migration was executed.

## Verification results

| Check | Result |
|---|---|
| Backend full suite | `68 passed`, 2 dependency deprecation warnings |
| Python compilation | `python -m compileall -q app migrations tests` passed |
| Dashboard tests | `10 passed` across 3 test files |
| Dashboard production build | `npm run build` passed |
| Flutter analysis | `flutter analyze` reported no issues |
| Flutter tests | `53 passed` |
| Android debug build | `flutter build apk --debug` passed |
| Alembic repository head | `20261219_0011` |
| Configured database current | `20261219_0010` |
| Offline SQL rendering | `python -m alembic upgrade 20261219_0011 --sql` passed without connecting to or changing the database |
| Physical device/external provider | Not tested |

## Migration commands (not executed)

After explicit approval, verify the intended database and backup, then from `backend`:

```powershell
python -m alembic heads
python -m alembic current
python -m alembic upgrade 20261219_0011
python -m alembic current
```

For another database at `20261219_0009`, review and apply `20261219_0010` first, then `20261219_0011`. Never run these commands against a different target based solely on this report.

## Local run commands

Backend, after configuring `backend\.env` and applying only approved migrations:

```powershell
cd backend
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Dashboard:

```powershell
cd dashboard
npm run dev
```

Android emulator:

```powershell
cd mobile
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

Debug APK:

```powershell
cd mobile
flutter build apk --debug
```

No new Android permissions were added. Current location permissions are used only for the existing location workflows and optional hospital application GPS. Continuous monitoring and emergency contact delivery require additional implementation, policy/permission review, and physical-device/provider tests before those features can be represented as operational.
