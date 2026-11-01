# Task 4.4A — secure appointment booking backend

## Audit and implementation plan (before code edits)

The existing `consultations.Consultation` stores clinical intake/notes and has no
schedule or booking lifecycle. Keep it separate; reuse its app, canonical auth
users, DoctorProfile, Hospital, DoctorHospitalAffiliation, membership scopes and
the current public credential/identity eligibility query. No PatientProfile or
additional patient/doctor identity model is needed.

Implement only the missing pieces:

1. Immutable timezone-aware single-capacity consultation slots, minimal patient
   appointments and append-only actor/status/reason audits, in the consultations app.
2. Locked transactional booking with current credential/hospital/affiliation gates,
   future slots, idempotency, unique active slot occupancy and PostgreSQL doctor/
   patient overlap exclusion constraints. Cancellation releases future capacity.
3. Scoped public availability, JWT patient list/detail/create/cancel, and authorized
   doctor/hospital management/status APIs, separate from public directory payloads.
4. Replace the always-false hospital booking database constraint with a verified/
   active prerequisite. Add explicit separately authorized audited activation; keep
   defaults false and disable booking on identity invalidation/inactivation.
5. A default-off booking API deployment switch, isolated functional/concurrency
   tests, migration checks and Android integration documentation. No Android edits.

No live migration, record approval, booking activation, patient/agentic write,
database reset, payment collection, commit or push is part of this implementation.
## Implementation outcome — 28 October 2026 (Asia/Kolkata)

Backend implementation and isolated validation are complete. **Live deployment
remains disabled**: neither new migration was applied to live PostgreSQL,
`BOOKING_API_ENABLED` is false, all live hospitals have booking false, and the live
database still retains its original always-disabled booking constraint. There are
no real eligible doctors/hospitals available to exercise a genuine booking.

UDR-001 remains **DRAFT**, revision **3**, location **APPROVED**, candidate **61**,
coordinates **24.588336, 73.679142**, booking **False**. No hospital or doctor was
verified, published or created in live data. No payments or Android UI changes
were implemented. Existing consultation, JWT, patient, agentic and diet/PDF flows
remain separate from appointment reservations.

## Models and migrations

All three new models live in the existing `consultations` app:

| Model | Purpose / retained data |
| --- | --- |
| `ConsultationSlot` | Canonical doctor/hospital FKs, immutable start/end instants and IANA display timezone, fixed capacity **1**, active flag, revision, creator/updater and timestamps. Explicit slots supply availability; no duplicate doctor or weekly-calendar identity model. |
| `Appointment` | Canonical auth-user patient FK and slot FK, immutable server-copied interval, patient-scoped UUID idempotency key, status, revision and timestamps. No symptoms, contact details, health profile, intake or payment data. |
| `AppointmentAudit` | Appointment, actual actor FK, old/new status, fixed operational reason code, revision and timestamp. Services append audits in the same transaction as each appointment change. No API exists for editing/deleting audits. Model-instance update/delete is blocked; privileged raw ORM/SQL remains outside this application-level guarantee. |

The existing `Consultation` clinical-note model is unchanged and is not a booking
reservation. Creating an appointment does not create a clinical Consultation,
PatientProfile, assessment, plan or payment record.

New migrations, generated and tested but **not applied to live PostgreSQL**:

- `community_care.0005_remove_hospital_care_booking_disabled_and_more`: replaces
  `care_booking_disabled` with `care_booking_requires_verified`. Only a VERIFIED,
  active hospital may have booking true. Existing flags are not changed.
- `consultations.0002_consultationslot_appointment_appointmentaudit_and_more`:
  creates the three models, indexes, unique/check/exclusion constraints and installs
  `btree_gist` on PostgreSQL if needed. It contains no business-data migration.

Vendor-aware migration operations skip PostgreSQL exclusions on SQLite and keep
schema state consistent for isolated tests. SQLite does not provide those overlap
guarantees. Reversal removes this app's constraints/tables but retains the shared
`btree_gist` extension. Rolling back the hospital constraint requires all booking
flags to be false first; migration rollback never silently disables live records.

Hospital identity invalidation, suspension and inactivation automatically clear
booking when saved through supported services/model saves. Re-approval or
reactivation does **not** automatically re-enable it. Existing hospital directory
edit/Admin forms continue treating booking as read-only.

## Eligibility, permissions and activation boundary

At each **new appointment creation**, a transaction rechecks:

1. Active authenticated patient account, reloaded under its row lock. Patient
   identity always comes from JWT, never a client-supplied `patient_id`.
2. Active VERIFIED doctor, synchronized legacy flag and current credential-review
   audit under the existing public doctor rules. A profile/certificate/flag alone
   is insufficient.
3. Active affiliation for **this exact doctor/hospital pair**.
4. Publicly eligible VERIFIED active hospital, acceptable import/duplicate review,
   and explicitly enabled booking.
5. Correct active slot belonging to that doctor/hospital, strictly future start,
   no active occupant and no overlapping active appointment for this patient.

Availability applies the same public doctor/hospital and exact-affiliation gates,
excludes occupied/inactive/past slots, and never serializes patient data. Other
eligible affiliations do not make an inactive selected affiliation bookable.

Management access is granted to the slot's linked doctor, active ADMIN members of
the hospital, or active superusers/users with **`consultations.manage_appointments`**.
Hospital STAFF and directory-manage/verify permissions alone do not grant access
to private appointments. Unassigned objects return 404. Patients can list/read/
cancel only their own appointments and view their own audit history. Staff output
adds only `patient_id`; no patient phone, email, profile or clinical notes are read.
History exposes actor role rather than account IDs; the actual actor remains in
the private database audit.

Explicit hospital activation is a separate operation requiring an active superuser
or **`consultations.enable_hospital_booking`**, current hospital revision, a
10–1,000 character operational reason and `readiness_confirmed=true`. The hospital
must already satisfy independent identity/public eligibility. Activation/disable
uses the existing VerificationAudit (`BOOKING_ENABLED` / `BOOKING_DISABLED`) with
actor, reason and revision; it grants no permissions and approves no identities.
Do not put patient information or credentials into operational reasons.

**No live activation was performed.** Future operators must complete genuine
hospital/doctor verification and operational readiness before using this endpoint.
UDR-001's unresolved evidence cannot be bypassed to test reservations.

## REST routes

All routes below are under `/api/booking/`; lists use
`{count, next, previous, results}`, default page size **20**, maximum **100**.

| Method / route | Scope and contract |
| --- | --- |
| `GET availability/` | Anonymous eligible future free slots. Optional `doctor_id`, `hospital_id`, `starts_after`, `starts_before`, `page`, `page_size`. Default window now through 31 days; requested window must increase and span at most 31 days. Default-off deployment returns 200 with count 0 without querying unapplied tables. |
| `POST appointments/` | JWT patient; JSON `slot_id`, UUID `idempotency_key`. Returns **201** on creation, **200** on exact replay. Initial status REQUESTED, revision 1. |
| `GET appointments/`, `GET appointments/{id}/` | JWT patient's own list/detail, including historical terminal records. |
| `POST appointments/{id}/cancel/` | Own appointment, `expected_revision`, optional reason PATIENT_REQUEST (default) or SCHEDULE_CHANGE. Before start only. |
| `GET appointments/{id}/history/` | Own paginated old/new status, reason, revision, timestamp and actor role. |
| `GET/POST manage/slots/`, `GET manage/slots/{id}/` | Authorized manager/doctor. Create JSON: `doctor_id`, `hospital_id`, explicit-offset `starts_at`, `ends_at`, IANA `time_zone` (default Asia/Kolkata). Slot creation also requires current booking eligibility. |
| `PATCH manage/slots/{id}/` | Only `is_active` and `expected_revision`. Times, timezone, doctor, hospital and capacity are immutable; create a replacement slot after safely cancelling/disabling the old one. Active appointments prevent deactivation. |
| `GET manage/appointments/`, `GET manage/appointments/{id}/` | Scoped doctor/hospital/global appointment management. |
| `POST manage/appointments/{id}/transition/` | `status`, `expected_revision`, fixed `reason` code; allowed lifecycle below. CONFIRMED rechecks provider/hospital/slot eligibility. |
| `GET manage/appointments/{id}/history/` | Scoped paginated audit history. |
| `POST admin/hospitals/{id}/booking/` | Separately authorized explicit activation/disable: `enabled`, `expected_revision`, `reason`, optional `readiness_confirmed` (required true to enable). Returns hospital ID, booking flag and new revision. |

No DELETE, arbitrary appointment PATCH, patient reassignment, slot reassignment,
fee/payment mutation or appointment creation on behalf of another patient is
available. Unknown/read-only request fields fail validation.

Errors use standard DRF responses: **400** invalid fields/window/reason,
**401** unauthenticated, **403** forbidden capability, **404** absent/unassigned
objects or invalid pages, **409** occupied slot, overlap, stale revision or invalid
lifecycle/current eligibility, **503** authenticated use while the booking API is
not deployed/enabled. Detail errors carry `detail`; validation errors identify
fields. Database error text and private response bodies are not returned.

### Illustrative Android request/response shapes

These IDs/names are contract examples only. Task 4.4B must use actual eligible
directory/availability responses, never these values or a hardcoded real facility.

```json
{"count":1,"next":null,"previous":null,"results":[{
  "id":900001,"doctor_id":900201,"doctor_name":"<eligible doctor name>",
  "hospital_id":900301,"hospital_name":"<eligible hospital name>",
  "starts_at":"2026-10-30T10:00:00+05:30","ends_at":"2026-10-30T10:30:00+05:30",
  "time_zone":"Asia/Kolkata","capacity":1
}]}
```

Creation request (with `Authorization: Bearer <patient access token>`):

```json
{"slot_id":900001,"idempotency_key":"7977bf5e-7a96-4ee4-b451-443fa4eb6391"}
```

Successful patient response shape:

```json
{
  "id":900101,"slot_id":900001,"doctor_id":900201,"doctor_name":"<eligible doctor name>",
  "hospital_id":900301,"hospital_name":"<eligible hospital name>",
  "starts_at":"2026-10-30T10:00:00+05:30","ends_at":"2026-10-30T10:30:00+05:30",
  "time_zone":"Asia/Kolkata","status":"REQUESTED","revision":1,
  "created_at":"2026-10-28T09:00:00+05:30","updated_at":"2026-10-28T09:00:00+05:30"
}
```

Patient cancellation: `{"expected_revision":1,"reason":"PATIENT_REQUEST"}`.
Staff confirmation:
`{"status":"CONFIRMED","expected_revision":1,"reason":"ACCEPTED"}`.
History rows contain `id`, `actor_role`, `previous_status`, `new_status`, `reason`,
`revision`, `timestamp`; they contain no user/contact/health payload.

## Lifecycle and scheduling policy

| Current state | Allowed next state / actor / timing |
| --- | --- |
| REQUESTED | CONFIRMED by authorized manager before start with current eligibility; DECLINED by manager; CANCELLED by patient/manager before start; NO_SHOW by manager at/after end. |
| CONFIRMED | CANCELLED by patient/manager before start; COMPLETED or NO_SHOW by manager at/after end. |
| CANCELLED, DECLINED, COMPLETED, NO_SHOW | Terminal; cannot be reopened, silently edited or reconfirmed. A new request requires a new eligible slot/request key. |

Reason codes: CONFIRMED → ACCEPTED; DECLINED → REQUEST_DECLINED or
PROVIDER_UNAVAILABLE; patient CANCELLED → PATIENT_REQUEST or SCHEDULE_CHANGE;
manager CANCELLED → PROVIDER_UNAVAILABLE, SCHEDULE_CHANGE or ADMIN_CORRECTION;
COMPLETED → VISIT_COMPLETED; NO_SHOW → PATIENT_ABSENT. Creation records REQUESTED.
Free-text medical/cancellation notes are deliberately not collected.

Capacity is **one**, and REQUESTED already reserves it. There is no waitlist,
automatic hold expiry or recurring timetable generator. Cancellation/decline
releases capacity atomically; a released future slot may receive a new request.
Past slots never become publicly bookable, regardless of the previous status.

Slots start strictly in the future and at most **365 days** ahead; duration is
**1 minute–4 hours**. All input timestamps require Z or an explicit `±HH:MM` offset;
naive wall-clock input is rejected. UTC-aware instants are persisted with a valid
IANA display timezone. Explicit offsets handle daylight-saving folds without
guessing. Response offsets follow Django's configured timezone; Android should
parse the instant and render using the returned `time_zone`.

Revocation/booking disable blocks new requests and confirmation, but existing
authorized users can still see history, decline or cancel future reservations
while the API deployment remains enabled. Disabling a hospital is the operational
way to stop new bookings; do not turn off the entire API when patients still need
history/cancellation access.

## Concurrency and database safeguards

Mutations use atomic transactions. Booking/status changes follow a consistent lock
order: **patient auth row → doctor → hospital → affiliation → slot → appointment**.
The patient lock uses PostgreSQL `FOR NO KEY UPDATE`, serializing that patient's
requests while permitting FK key-share locks. Scheduling locks the same doctor/
hospital/affiliation context, so overlapping schedule creation is serialized too.
Eligibility is read again while relevant rows are locked. Supported identity,
membership, affiliation and booking services remain the write boundary.

Database safeguards in PostgreSQL:

- Partial unique slot occupancy for REQUESTED/CONFIRMED appointments.
- Patient + UUID key uniqueness across all statuses.
- GiST exclusion for **active doctor-slot** intervals, across hospitals.
- GiST exclusion for **active patient-appointment** intervals, across doctors.
- `[start,end)` intervals permit adjacent appointments; check constraints enforce
  capacity one, valid interval/duration and allowed statuses.
- Appointment status changes and their new revision/audit commit or roll back
  together. Constraint collisions map to generic 409 responses.

The appointment interval is server-copied from its immutable slot for the
patient-wide exclusion index; API clients cannot supply/change it. These database
constraints complement service eligibility checks; privileged raw SQL/ORM must not
be used to bypass the supported scheduling/audit boundary. SQLite's functional
tests do **not** prove row-lock or PostgreSQL exclusion behavior. The design uses
the documented [Django PostgreSQL exclusion constraints](https://docs.djangoproject.com/en/5.1/ref/contrib/postgres/constraints/)
and [PostgreSQL constraint semantics](https://www.postgresql.org/docs/current/ddl-constraints.html#DDL-CONSTRAINTS-EXCLUSION).

Idempotency: Android generates one UUID per booking intent and retains it across
timeouts/retries for the **same slot**. An exact replay returns the existing
appointment without a second audit, even if its state has changed since creation;
it does not create a fresh booking or bypass eligibility. Reusing the UUID for a
different slot is 409. After cancellation, a new request requires a new UUID.

## Tests, migration checks and preservation evidence

| Check | Result |
| --- | --- |
| Isolated PostgreSQL 18 | **29 passed**: 19 booking functional tests, 7 PostgreSQL concurrency/constraint tests and 3 existing migration preservation tests. No skips/failures. |
| Broad isolated SQLite regression suite | **265 run: 255 passed, 10 skipped**, no failures. Includes care/doctor/verification, imports/geocoding, authentication and agentic assessment/generation/PDF tests. Seven PostgreSQL tests skip intentionally; three existing real graph/RAG/PDF smokes are opt-in. |
| Final SQLite booking checks after input hardening | **19 passed**; a further isolated DST-fixture determinism check passed. |
| Migration/model checks | `makemigrations --check --dry-run`: **No changes detected**. Django system checks: **no issues**. |
| Live preservation | All **10** protected directory/permission model digests match; existing patient/agentic/clinical counts and timestamp maxima match. Live migration-history digest unchanged; booking tables absent and old always-disabled constraint retained. |
| Live default-off API smoke | Availability **200, count 0**; anonymous patient/management lists **401**. No live booking/activation mutation was attempted. |
| Android | No source changes, UI work, APK build/install or device tests for 4.4A. Task 4.4B consumes the contract above. |

Real PostgreSQL tests use `scripts/run_booking_pg_tests.py`: a **new** temporary
cluster on a random loopback port, fresh ephemeral credentials and a unique
`test_booking_` database. The live role cannot create databases and was not changed.
No live credentials were used. Django destroyed only the isolated test database;
the helper then stopped its own cluster successfully. Password bootstrap files
were removed and generated artifacts remain under ignored `build/`.

Test coverage includes JWT patient identity, ownership/privacy, missing current
credential evidence, disabled/unverified/inactive hospitals/doctors, exact active
affiliation, past/disabled slots, offset/timezone/DST and scheduling boundaries,
cancellation deadline/capacity release, stale revisions/invalid transitions,
explicit activation and automatic invalidation. PostgreSQL tests directly exercise
same-slot competing patients, duplicate-key retries, patient overlap across doctors,
overlapping slot creation, racing status updates, raw constraint collisions and
adjacent intervals. SQLite migration rollback portability was fixed and retested.

Private preservation checks intentionally compare **only counts/timestamp maxima**,
not patient health contents. They cannot establish that every private field was
unchanged independently of application timestamps. The implementation did not
invoke profile/assessment/plan APIs or make live business writes.

Evidence: [sanitized booking validation report](import-reports/appointment-booking-validation.json).
Local logs: `build/booking-postgres-tests.txt`, `build/booking-postgres-run.json`,
`build/booking-regression-sqlite.txt`, `build/booking-final-functional-tests.txt`,
`build/booking-migration-tests.txt`, `build/booking-db-before.json`,
`build/booking-db-after.json`.

## Deployment and Task 4.4B boundaries

1. Review/apply the two migrations in a controlled deployment, with `btree_gist`
   available and appropriate migration-role privileges. They have **not** been
   applied to live PostgreSQL by this task. Preserve existing audit/location rows.
2. Only after migration, opt into the API with `BOOKING_API_ENABLED=true`; default
   remains false. This switch alone never enables a hospital or verifies a doctor.
   Assign the two new operational permissions only through the normal authorized
   account-management process; no live permission assignments were made here.
3. Complete genuine doctor credentials, hospital identity and affiliation reviews,
   then explicit operational hospital activation and future slot creation. There
   is currently no eligible real facility/provider for a genuine booking test.
4. For Android 4.4B, use public availability and JWT private appointment routes;
   show REQUESTED separately from CONFIRMED, preserve the idempotency UUID on
   retries, refresh on 409, display empty/disabled/error states, and reload revision
   before cancellation. Use encoded timestamp query parameters. Do not treat the
   older `/consultation/create` clinical-intake route as a reservation API.
5. No payments, notifications/reminders, waitlists, automatic hold expiry, recurring
   schedules or clinical-record linkage are implemented in this backend slice.
   Configure deployment monitoring/rate limiting and operational handling of pending
   requests before rollout. No throughput/large-load guarantee is claimed.

At completion of Task 4.4A the project was pinned to Django **5.1.4**; its
[versioned official documentation marks 5.1 unsupported](https://docs.djangoproject.com/en/5.1/ref/contrib/postgres/constraints/).
Task 4.5 subsequently updated the source pins and tested Django **5.2.18** in a
separate environment; see [the integration/security readiness report](booking-integration-readiness.md).
The existing local backend environment was not upgraded in place. Unresolved
dependency advisories still block production rollout. No dependency upgrade was
bundled into Task 4.4A itself. Existing
Android lint blockers from Task 4.3 were not changed or rerun.

No commit or push was performed.
