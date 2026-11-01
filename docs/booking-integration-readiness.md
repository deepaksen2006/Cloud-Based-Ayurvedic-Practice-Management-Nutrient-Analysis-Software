# Task 4.5 — booking integration and security readiness

Validated **28 October 2026 (Asia/Kolkata)**. **Real PostgreSQL-backed booking and
cancellation passed on the OnePlus using synthetic accounts in a separate cluster.
Live rollout remains BLOCKED.** No live migration, provider approval, booking
activation, patient write, payment, commit or push was performed.

## Phase results

| Phase | Result | Evidence / limit |
| --- | --- | --- |
| 1. Security and dependencies | **BLOCKED** | Supported framework upgrades tested; broader scan still reports nine advisory entries in three packages. This is not a security certification. |
| 2. Isolated PostgreSQL | **PASS** | New loopback-only PostgreSQL 18.6 cluster, migration forward/reverse/forward, constraints/indexes and 29 targeted tests. |
| 3. Real HTTP integration | **PASS** | JWT, booking, idempotency, concurrent requests, patient/staff scope, cancellation and eligibility negatives against the actual server/database. |
| 4. OnePlus end-to-end | **PASS** | Actual Compose screens and Retrofit clients created/cancelled PostgreSQL appointments; real token refresh, conflict, account denial and USB offline/recovery passed. |
| 5. Safety and regression | **PASS** | Protected live comparisons matched; 262 Django tests passed, three opt-in tests skipped; 204 Android unit and 21 device tests passed. **Lint separately FAILS** on three existing errors. |
| 6. Deployment plan | **PASS** | Checklist below is prepared. TLS, restore rehearsal, load testing, full dependency remediation and provider approvals remain rollout gates. |

Machine-readable evidence: [sanitized validation report](import-reports/booking-integration-readiness.json).

## Dependency and security audit

The existing `backend/.venv313` was inspected without upgrading it. It still has
Django **5.1.4**. The earlier scheduling documentation already identified its
unsupported branch. The [official support table](https://www.djangoproject.com/download/)
lists 5.2 as an LTS branch supported through April 2028. The
[6 October security release](https://www.djangoproject.com/weblog/2026/oct/06/security-releases/)
fixes language-code and header-parsing denial of service, spatial-input request
forgery, editable-primary-key formset authorization, and a geometry mitigation
bypass. Unsupported 5.1 is not a supported patched option. Version-based advisory
matches do not establish that each issue is exploitable through this application.

Source pins were updated only after the candidate environment passed regression
tests. **Existing local/live processes were not upgraded or restarted.**

| Dependency | Original environment | Tested candidate |
| --- | --- | --- |
| Django | 5.1.4 | **5.2.18** |
| Django REST Framework | 3.15.2 | **3.18.3** |
| SimpleJWT | 5.3.1 | **5.5.1** |
| psycopg2-binary | 2.9.10 | **2.9.13** |
| Pillow | 11.0.0 | **13.0.0** |
| python-dotenv | 1.0.1 | **1.2.2** |
| PyJWT | 2.14.0 | **2.15.1** |
| certifi | 2026.7.22 | **2026.10.23** |
| filelock | 4.0.1 | **4.2.4** |
| aiohttp | 3.14.3 | **3.14.4** |
| pypdf | 6.19.0 | **6.21.2** |
| setuptools | 84.0.0 | **84.1.0** |

The latter transitive fixes are constrained in `backend/security-constraints.txt`;
constraints do not install optional dependencies. The isolated tooling also uses
pip **26.2.2** and pip-audit **2.10.1**. The resolver selected asgiref **3.13.0**;
sqlparse remained **0.6.0**. `pip check` reports no broken requirements.

The [DRF release notes](https://www.django-rest-framework.org/community/release-notes/)
document October header negotiation, charset and token-deletion security fixes;
3.18.3 also corrects the 3.18.2 ordering regression. DRF 3.18 requires a newer
Django than 5.1. [SimpleJWT's stable support page](https://django-rest-framework-simplejwt.readthedocs.io/en/stable/getting_started.html)
still lists older Django/DRF combinations; it does **not** explicitly certify this
combination. Its [5.5.1 release](https://github.com/jazzband/djangorestframework-simplejwt/releases/tag/v5.5.1)
changes user-ID claim serialization and fixes blacklist integration. This project
does not install the blacklist app. Actual login/refresh and numeric/string local
session partitioning worked in the tested combination; upstream support claims
are not inferred from those tests.

[Psycopg release notes](https://www.psycopg.org/docs/news.html) describe parser and
interval fixes since 2.9.10. The tested wheel reports libpq **18.4**; the isolated
server reports **18.6**, a supported current minor in the
[PostgreSQL version policy](https://www.postgresql.org/support/versioning/).
Native library/OS vulnerability coverage is not provided by pip-audit.

### Unresolved advisories and environment limits

The original scan reported **147 entries in 15 packages**. After the candidate
updates it reports **9 entries in 3 packages**. Scanner duplicates/aliases are
included in those counts; they are not 147 or nine distinct vulnerabilities.
No findings were suppressed to obtain this result.

| Remaining package | Scanner entries | Required follow-up |
| --- | --- | --- |
| chromadb 1.5.9 | `PYSEC-2026-311` twice; `PYSEC-2026-3813`, `3814`, `3815` | No fixed versions supplied by the scan. [Upstream issue 7909](https://github.com/chroma-core/chroma/issues/7909) records the same unresolved release finding. Obtain an upstream fix or a reviewed remediation/isolation decision; do not silently waive it. |
| oauthlib 3.3.1 | `PYSEC-2026-4114` twice; `CVE-2026-49272` | Scanner proposes **4.0.0**. The [upstream advisory](https://github.com/oauthlib/oauthlib/security/advisories/GHSA-3jp2-3mrg-2vxc) concerns device-code validation. A potentially breaking major upgrade of this adjacent dependency was deferred; applicability and dependent integrations need review. |
| opentelemetry-api 1.44.0 | `CVE-2026-114603` | [Upstream advisory](https://github.com/open-telemetry/opentelemetry-python/security/advisories/GHSA-xcq7-p3pf-p88h) identifies a tracestate parsing fix in **1.45.1**. Upgrade the SDK/exporter/API family together and test the agentic/RAG integration. |

The candidate venv is `build/readiness-venv`, running **Python 3.13.14**. It has its
own patched packages and reuses the existing large ML package set via a `.pth`
fallback. No install/uninstall targeted the original venv. This is **not a clean,
fully locked deployment installation**. Python 3.12 remains the documented
deployment runtime but was unavailable here; reproduce a clean install and the
full checks there before deployment. The real RAG/agent/PDF opt-in integrations
were skipped, rather than claimed tested. No unrelated agentic implementation
was changed to address these findings.

`manage.py check` passed. `check --deploy` reported **security.W004** (HSTS) and
**security.W008** (HTTPS redirect). It exits zero by default for warnings, so that
exit code is **not** a clean security gate. The actual test uses loopback HTTP over
USB, not deployed TLS. Production proxy trust, native libraries, infrastructure
and a full OS/container scan remain unverified.

## Isolation, schema and concurrency

The final server used a newly initialized cluster under
`build/booking-readiness-b7d3fa15bd98/`, PostgreSQL port **54333**, database
`booking_e2e_d6cfda09179b2603dfcd49f368bf4699`, and HTTP port **54334**.
This is **not vedamrit_dev**, does not use port 5432, and uses a new synthetic
database role/password. No live connection credential was reused.

Before migrations or fixtures, the runner checked the exact connected database,
server port and database comment against a newly generated filesystem marker.
`VEDAMRIT_SKIP_ENV_FILE=1` prevents loading `backend/.env`. The separate test
settings assert the loopback host, database prefix, nonstandard port and marker.
The isolated HTTP middleware repeats the connected-database check on every
request and requires the marker header. Neither the attestation URL nor this
middleware is included in the production URLconf.

All prerequisites and both scheduling migrations were applied **only here**:

- `community_care.0005_remove_hospital_care_booking_disabled_and_more`
- `consultations.0002_consultationslot_appointment_appointmentaudit_and_more`

No additional application migration was needed in Task 4.5. `makemigrations
--check --dry-run` passed. Before seeding, consultations was reversed to 0001,
Community Care to 0004, then both were migrated forward again successfully.
Existing migration-preservation tests also passed. This proves the exercised
disposable-schema reversal, **not a lossless rollback of a populated booking DB**.
Reversing consultations 0002 drops appointment data. Reversing care 0005 requires
booking flags false; the old constraint must not be restored over enabled rows.
The shared `btree_gist` extension intentionally remains on reversal.

Catalog inspection confirmed:

- `booking_doctor_slot_no_overlap` and `booking_patient_no_overlap` PostgreSQL
  exclusion constraints, with half-open intervals allowing adjacent times.
- `booking_patient_idempotency`, `booking_one_audit_per_revision`, and the
  partial unique `booking_single_active_slot` index.
- Interval/duration, capacity-one and lifecycle check constraints;
  `booking_slot_search_idx` and `booking_patient_time_idx`.

The seven PostgreSQL concurrency tests used independent connections for competing
patients, identical idempotency requests, patient overlaps across doctors,
overlapping slot creation, stale status transitions, direct constraint violations
and adjacent intervals. Actual threaded HTTP additionally returned **201/409** for
two patients racing one slot, and **201/200** for identical-key concurrent retries.
Only one active occupancy and one creation audit existed for each winning request.
SQLite was not used as evidence for concurrency safety.

The runner stopped its HTTP server and cluster successfully. All task-created
clusters are stopped. Temporary bootstrap/password files were removed. The test
USB forwarding was removed at completion; the original port-8000 forwarding was
not altered. Retained ignored cluster artifacts contain synthetic data only.

## Real HTTP and OnePlus evidence

The synthetic hospital, doctor, affiliation and operational activation were
created using existing services/review transitions in the proven disposable DB.
Their evidence references explicitly describe test fixtures, not actual credentials.
No imported UDR hospital or genuine patient account was used.

Actual HTTP checks covered:

- `/api/auth/login/`, `/api/auth/token/refresh/`, public
  `/api/booking/availability/`, patient creation/list/detail/cancel/history,
  and manager confirmation through `/api/booking/manage/appointments/{id}/transition/`.
- Same UUID and slot replay returns the same appointment with no second creation
  audit. Competing occupancy and stale cancellation revisions return 409.
- Other-patient details/cancellation return 404; an ordinary patient's management
  list is empty. Confirmation and cancellation produce successive audit revisions.
- Booking and availability reject booking-disabled, DRAFT/inactive hospitals,
  unverified/inactive doctors, inactive affiliations and missing affiliations.
  Synthetic fault-injection changes were restored; these were never live records.

The full Django suite also tested missing/current credential evidence, revoked
evidence, eligible affiliations, unauthorized management, timezone offsets,
expired slots, cancellation boundaries, invalid transitions, safe public doctor
serialization and the legacy private-profile exposure regression.

The OnePlus **CPH2619, API 35**, ran a separate debug application
**`com.vedamrit.bookingtest`**, labelled **VedAmrit Booking Test**. It has a separate
Android UID, JWT preferences and pending-request store. The normal `com.vedamrit`
app and its real patient's session were not used for authenticated integration.
Gradle requires a nonce and a loopback port other than 8000; isolation release
builds are rejected. An APK asset is checked against the server report **before
installation**, and the instrumentation repeats those checks before login.

In this build, each directory/auth/booking request must first obtain an exact
database/marker attestation. Wrong markers, a live database name, a true live flag
or a missing endpoint prevent private POSTs. Redirects are disabled. Attestation
connections are closed after each probe so a changed USB destination cannot reuse
an old keep-alive tunnel. Normal builds leave the clients' behavior unchanged.
The nonce is a test marker, not a production authentication control.

**RealBookingIntegrationTest** used production Retrofit contracts, repositories
and Compose Community Care screens, with **no MockWebServer**:

1. Logged in two synthetic accounts; a signed expired access token caused a real
   401, successful refresh, and retried private request.
2. Navigated doctor → hospital → date → slot → review. A second account reserved
   the selected slot while it was under review; the UI handled the real 409 and
   removed that occupied slot.
3. Selected another slot and submitted; duplicate confirm calls created only one
   new request. My Appointments and details displayed the stored REQUESTED record.
4. Kept the appointment at the first confirmation dialog, then cancelled it;
   PostgreSQL recorded REQUESTED → CANCELLED with the patient reason and revision 2.
5. The other account received 404 for that appointment. Account switching cleared
   the old UI state; an expired refresh token produced 401 and cleared test tokens.
6. The driver removed only the isolated USB reverse port. The actual transport
   failed, the UI displayed offline feedback, then recovered after forwarding was
   restored. The PostgreSQL server stayed available throughout.

Earlier harness attempts exposed a refresh-assertion timing race and the fact that
removing an ADB forward does not close existing keep-alive connections. Both were
corrected; the final complete test passed. The final disposable DB contains two
cancelled device-patient requests from the successful booking/cancellation portion
of those attempts, each with exactly one REQUESTED and one CANCELLED audit. The
successful final flow added one new request; prior attempts were not hidden or
represented as extra passing tests.

The **20 existing device tests** separately passed: 11 booking, five doctor and
four hospital/map tests. Their positive paths use **MockWebServer fixtures**;
their live empty-directory/booking/map checks are anonymous, read-only calls to
the original backend. They are not counted as real PostgreSQL booking evidence.

The isolated debug APK and test APK were built and installed. Built and installed
app APK SHA-256 both equal:

`7db6c9c468fe5b4fa4db6bf7a49030943171c5ed54c11d5b578639855be95ce5`

APK: `app/build/outputs/apk/debug/app-debug.apk`. The installed isolated app now
fails closed/offline because its temporary server has been stopped. The normal
app remains installed. Screenshots of real request, cancellation, conflict and
offline feedback were retrieved and inspected under
`build/booking-real-device-evidence/`; they contain synthetic provider data only.
MapTiler keys remained in ignored configuration and were not printed or copied
into this report. `local.properties` remains ignored.

## Tests and live preservation

| Check | Result |
| --- | --- |
| Targeted PostgreSQL tests | **29 passed**: 19 functional, seven concurrency/constraints, three migration tests. |
| Full PostgreSQL regression | **265 run: 262 passed, three skipped**, zero failures/errors. The targeted tests are included in this larger suite. |
| Android unit tests | **204 passed**, zero failures/errors/skips; 201 existing tests plus three isolation-guard tests. |
| OnePlus fixture/live-empty regressions | **20 passed**, zero failures/skips. |
| OnePlus real PostgreSQL integration | **1 passed**, zero failures/skips on the final complete run. |
| APK build/install/hash | **PASS** for the isolated debug/test APKs. |
| Android lint | **FAIL: existing three errors, 115 warnings, one hint**; zero new isolation/booking findings. |

The skipped Django cases are the opt-in actual RAG, agentic-generation and PDF
integrations; they were not executed against external providers. The full module
list is preserved in the JSON report. Final unit XML proves success independently
of the combined Gradle command's nonzero exit caused by lint.

Unchanged lint errors: `agentic/PublicPdfDownloads.kt:55` (API 29),
`res/values/themes.xml:8` (API 29 attribute), and `PatientProfileScreen.kt:955`
(ViewModel construction inside a composable). They were not suppressed.

`scripts/audit_booking_readonly.py` used PostgreSQL **REPEATABLE READ, READ ONLY**
before and after. All **10** protected Community Care/doctor/permission-model
digests matched, including hospital memberships, location candidates, geocoding
and verification audits. Existing patient/agentic/clinical **counts and maximum
timestamps** matched. New live appointment tables are still absent and the live
migration-history digest matched. This is a scoped metadata comparison, not proof
that every private field or every auth M2M grant stayed byte-for-byte identical.
No real patient content was exported to investigate preservation.

UDR-001 remains **DRAFT, revision 3, location APPROVED, candidate 61**, at
**24.588336, 73.679142**, booking **false**. Enabled live hospital count is **0**.
Final anonymous live requests to hospitals, doctors and booking availability each
returned **200, count 0**. No real hospital/doctor became public or bookable.

## Deployment, backup, rollback and monitoring checklist

These are future rollout gates, **not authorization or a record of live execution**.

1. Resolve the outstanding dependency advisories or document reviewed, enforceable
   remediation. Build a locked deployment artifact on the selected Python runtime,
   repeat security/regression scans, review native libraries and fix the lint gate.
2. Configure a strong secret/JWT key, DEBUG false, explicit hosts/origins, production
   WSGI/ASGI serving, HTTPS and secure cookies. Validate the proxy hop that can set
   forwarded protocol; reject client-supplied forwarding headers. Configure edge
   request/body/header limits and auth/booking rate limits. Re-run `check --deploy
   --fail-level WARNING` against actual deployment settings. Stage HSTS carefully;
   do not assume loopback testing validates certificates, proxy trust or TLS.
3. Before any approved deployment, take encrypted, access-controlled PostgreSQL
   logical backups plus required role/extension metadata, record versions and
   checksums, and **restore into another isolated database**. Verify audit rows,
   identity/location records and booking data there. Define retention, RPO/RTO and
   an accountable restore operator. No live backup/restore rehearsal was claimed here.
4. Keep `BOOKING_API_ENABLED=false`. Review `migrate --plan`, schema/constraint
   preconditions and `btree_gist` availability with a separate migration role.
   Rehearse the two migrations on a sanitized restored clone; measure locks and
   execution time. The runtime DB role must not have cluster-superuser privileges.
5. Confirm genuine hospital identity and doctor registration/qualification evidence,
   current public affiliations and independent authorized audits. Resolve UDR-001's
   documented identity/address evidence separately. Assign operational permissions
   only through the established human process. Do not approve records to populate UI.
6. After approved migration, enable the deployment API only as a controlled canary.
   Hospital booking requires a separate readiness attestation and authorized
   activation. Create reviewed future slots; verify patient scoping, timezone and
   cancellation behavior before expanding. No payments are included.
7. For incident rollback, stop admission of new requests first and preserve existing
   appointment access/operational handling. **Setting the global flag false also
   blocks patient appointment APIs**, so plan support for existing patients.
   Disabling a provider's admission must not erase its appointments or audits.
   Avoid reversing 0002 over data; prefer a compatible application rollback with
   schema retained, or an explicitly planned restore. Never force the old care
   constraint over enabled hospitals. Reconcile writes against the recovery point.
8. Monitor latency, 5xx/503, authorization/refresh failures, 409/lock-timeout rates,
   slot contention, pending-request age, cancellation failures, audit continuity,
   backup freshness and provider-eligibility drift. Redact JWTs, passwords, request
   bodies and patient identifiers from routine telemetry. Configure alert owners,
   incident handling, retention/access controls and a load/concurrency rehearsal.

## Reproduction and local artifacts

Use the tested `build/readiness-venv` or first prepare a fresh isolated environment
with the reviewed pins. Do not point these commands at the live settings/DB.

```powershell
# Terminal 1: initializes its own cluster, proves isolation, migrates, tests,
# seeds synthetic fixtures and waits with a guarded HTTP server (90-minute cap).
.\build\readiness-venv\Scripts\python.exe scripts/run_booking_integration.py
```

In a second terminal, wait for `stage=ready-for-oneplus` in the report named by
`build/booking-readiness-current/path.txt`. Then:

```powershell
$bookingRun = Get-Content build/booking-readiness-current/path.txt
$bookingReport = Get-Content "$bookingRun/report.json" -Raw | ConvertFrom-Json
if ($bookingReport.stage -ne 'ready-for-oneplus') { throw 'Isolated server not ready' }
.\gradlew.bat --offline "-PagenticApiBaseUrl=http://127.0.0.1:$($bookingReport.http_port)/" "-PbookingIsolationMarker=$($bookingReport.marker)" :app:assembleDebug :app:assembleDebugAndroidTest
.\build\readiness-venv\Scripts\python.exe scripts/drive_booking_device.py
# Optional full isolated PostgreSQL regression suite:
Set-Content build/booking-readiness-current/run-regression 'run'
# Stop only after the device/regression runs finish:
Set-Content build/booking-readiness-current/stop 'stop'
```

The driver transfers synthetic credentials through stdin to the isolated app's
private bootstrap file, never command arguments. The test consumes that file;
successful completion/runner shutdown removes the host copy. The generated nonce
and database name are nonsecret attestations. No real account credentials are needed.

Logs: final run `build/booking-readiness-b7d3fa15bd98/` (`postgres-tests.log`,
`migrations.log`, `reversal.log`, `migration-check.log`, `deploy-check.log`,
`http-server.log`, `oneplus-real.log`); full regression
`build/booking-readiness-6b162b1c0a4c/regression.log`; Android
`build/readiness-device-regressions.txt`, `build/readiness-android-build.txt`,
`build/readiness-isolated-build.txt`, `build/readiness-final-android-checks.txt`;
scans `build/readiness-original-audit.json`, `build/readiness-final-audit.json`;
preservation `build/readiness-live-before.json`, `build/readiness-live-after.json`.

**Validation is complete within the documented scope. Production security and
genuine provider onboarding remain blocked; no real booking was enabled.**
