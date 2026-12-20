# Migration 20261219_0010 Safety Review

**Review date:** 2026-12-18

**Status:** Prepared for explicit approval, not approved or executed.

## Revision verification

Read-only checks produced:

- `python -m alembic heads` → `20261219_0010`
- `python -m alembic history -r 20261219_0009:20261219_0010` → `20261219_0009 -> 20261219_0010`
- `python -m alembic current` → `20261219_0009`
- Direct read-only database probe:
  - `alembic_version.version_num = 20261219_0009`
  - `users.hospital_id` absent
  - `hospital_requests` table absent

The configured database is therefore genuinely at revision `0009`, not at `0010`.

## Upgrade operations

Migration `20261219_0010_hospital_response.py` performs only additive DDL:

1. Adds nullable `users.hospital_id BIGINT`.
2. Adds `fk_users_hospital_id_hospitals` referencing `hospitals.id` with `ON DELETE RESTRICT`.
3. Replaces `ck_users_role` with the role list containing `admin`, `dispatcher`, `operator`, and `hospital`.
4. Adds `ck_users_hospital_link` to require hospital users to have a hospital and non-hospital users to have no hospital.
5. Creates `hospital_requests` with:
   - BigInteger primary key.
   - Non-null incident and hospital foreign keys.
   - Nullable actor foreign keys.
   - Pending server default.
   - Status check constraint.
   - Unique `(incident_id, hospital_id)` constraint.
   - Nullable response, delivery, and expiration timestamps.
   - Non-null created/updated timestamps with database defaults.
6. Creates both hospital-request indexes.
7. Updates Alembic revision to `0010`.

## Existing-data safety

The upgrade preserves existing users and incidents.

- Existing users receive `hospital_id = NULL` and remain valid under `ck_users_hospital_link`.
- The current role constraint is replaced with an expanded constraint; existing role values remain valid.
- The users foreign key has no existing non-null values to validate.
- No incident, hospital, ambulance, assessment, call, or assignment rows are updated or deleted.
- The new table starts empty.
- `ON DELETE RESTRICT` prevents accidental deletion of incident/hospital records referenced by hospital requests.
- Actor foreign keys use `SET NULL`, preserving requests if a requesting/responding/delivery actor is deleted.

## Downgrade operations

Downgrade is conservative:

1. It refuses to run while any hospital request or hospital-role user exists.
2. It drops both hospital-request indexes.
3. It drops `hospital_requests`.
4. It drops `ck_users_hospital_link`.
5. It replaces `ck_users_role` with the original three-role constraint.
6. It drops the hospital foreign key.
7. It drops `users.hospital_id`.

A downgrade guard implementation defect was found and corrected: online mode checks for hospital data, while offline SQL generation skips runtime counts. This allows Alembic to generate downgrade SQL without evaluating the offline connection.

## Model and SQL reference comparison

The migration matches:

- `backend/app/models/user.py`
- `backend/app/models/hospital_request.py`
- `backend/app/models/hospital.py`
- `database/schema.sql`

Read-only SQLAlchemy metadata comparison against revision `0009` reported exactly five missing metadata objects:

- `hospital_requests` table
- hospital-status index
- incident-status index
- `users.hospital_id`
- `fk_users_hospital_id_hospitals`

No additional schema differences were reported.

The SQL reference has the named user hospital foreign key added after the `hospitals` table definition. The migration adds the same constraint with `ON DELETE RESTRICT`. Constraint names and deletion behavior match the models.

## Alembic check result

`python -m alembic check` returned exit code `-1` with:

`FAILED: Target database is not up to date`

This occurs because the configured database is at `0009` while the repository head is `0010`. Alembic stops at revision-state validation before generating metadata differences. The direct metadata comparison instead reported exactly the expected five objects for migration `0010`.

## Read-only command results

- Upgrade SQL generation succeeded and showed only the expected column, constraints, table, indexes, and Alembic revision update.
- Downgrade SQL generation succeeded after the offline guard correction.
- Migration graph has one branch and one head: `20261219_0010`.
- Focused Phase 8 backend tests: 6 passed.
- Backend Python compilation: passed.

## Residual review requirements

Before applying the migration, the approved operator should verify:

- The target database revision is still `20261219_0009`.
- No unexpected concurrent schema changes exist.
- A current backup or snapshot is available.
- The exact SQL is reviewed in a transaction-capable deployment window.
- No downgrade or data deletion is attempted unless the conservative downgrade guard conditions are met.

No migration was executed and no Supabase data was modified.

## Approval recommendation

Migration `0010` is structurally ready for explicit migration approval. It is not presently approved or applied.
