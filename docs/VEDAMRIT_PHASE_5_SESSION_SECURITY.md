# VedAmrit Phase 5 — Authentication and session security

**Date:** 7 November 2026, Asia/Calcutta. **Acceptance:** Phase 5 implementation and scoped automated/device acceptance passed, with the operational limits below. **Phase 6 has not started.**

**Final results: 1,134 passed, 0 failed/errors, 5 skipped (1,139 checks/scenarios).** Revoked sessions cannot recover access through refresh or replay; Android credentials use Keystore-backed authenticated encryption; patient and doctor regressions pass. This is development acceptance, not production-release certification.

Reviewed the Phase [1](VEDAMRIT_PHASE_1_BASELINE.md), [2](VEDAMRIT_PHASE_2_REVIEW_INTEGRITY.md), [3](VEDAMRIT_PHASE_3_APPROVED_PDF.md), [4](VEDAMRIT_PHASE_4_DOCTOR_WORKFLOW.md), and [development roadmap](VEDAMRIT_DEVELOPMENT_ROADMAP.md) reports. The actual Phase 4 filename is `VEDAMRIT_PHASE_4_DOCTOR_WORKFLOW.md`, without an intervening directory. Existing uncommitted work was preserved. All new database writes and migrations used a separately initialized, task-owned PostgreSQL cluster. No configured database migration, production-data access/change, deployment, or real patient/doctor credentials were used.

## Threat model and confirmed weaknesses

| Threat / original weakness | Phase 5 control | Boundary / residual risk |
|---|---|---|
| A copied access JWT survived local logout for up to eight hours. | Every JWT-authenticated request checks a persisted session; access lifetime is five minutes. | A request already admitted before revocation can finish. Revocation does not retract downloaded documents. |
| Stateless refresh restored a locally discarded session. | Refresh checks session ownership, revocation, expiry, password stamp and refresh-JTI digest under locks. | Possession of a valid refresh remains a bearer credential until revocation/expiry; no device attestation or refresh reuse detection is claimed. |
| Refresh could race logout/password reset; Android separately checked then saved tokens. | Shared user/session lock order on the server; atomic snapshot/epoch comparison and replacement on Android. | PostgreSQL row locks were tested. SQLite is not evidence for those concurrency guarantees. |
| Patient and doctor JWTs were plaintext SharedPreferences values; patient credentials were not excluded from backup. | Separate Keystore keys, AES-GCM envelopes and explicit backup/transfer exclusions for both stores. | A compromised process/rooted device can invoke authorized crypto and inspect process memory. |
| Account changes retained private caches; late callbacks could publish old state. | Role-specific stores, session epochs, guarded refresh/login, ViewModel generation checks and private-cache cleanup. | Owner-created public Downloads/external viewer copies and server records are retained. |
| Password changes had no JWT-wide revocation policy. | Password change/reset revokes every JWT session for that account; password-stamp mismatch independently fails authentication. | Privileged bulk SQL bypasses model audit signals; password-stamp checks still reject credentials after a bulk password change. |
| Client-side verified-doctor flags could become stale. | Existing Phase 4 server checks remain on clinical reads/actions, including after refresh. | Suspended doctors can read their own identity/status to understand suspension; they cannot read assigned patient reports or review them. |

## Server session design

SimpleJWT remains the signing, parsing and token-type implementation. Installed versions were retained: Django 5.1.4, DRF 3.15.2, SimpleJWT 5.3.1, Python 3.13.14. No blacklist app or duplicate authentication stack was introduced. The [SimpleJWT settings contract](https://django-rest-framework-simplejwt.readthedocs.io/en/stable/settings.html) informs lifetime and authentication integration; revocation is enforced by this project's session model.

`AuthSession` contains a random UUID, user reference, role-purpose label, creation/absolute expiry, revocation time/reason, SHA-256 of the random refresh `jti`, and a keyed HMAC stamp derived from the persisted password hash. **No raw access JWT, refresh JWT, password or medical snapshot is stored in either session/audit table.** User deletion anonymizes the session's user reference while preserving its audit events.

Issued JWTs carry `sid` and integer `sv=1`. The server checks those claims and current database state on every authenticated request, including voice, medical-document and doctor views that previously declared their own JWT authenticator. There is no stale session-state cache and no compatibility fallback for unbound legacy JWTs. Missing, malformed, expired, revoked, password-mismatched and inactive-account credentials fail closed. Expired/revoked JWTs return 401 / `token_not_valid`; anonymous protected access also returns 401. The existing voice/document response envelopes retain their own consistent 401 error representation.

Refresh has a **fixed, non-sliding 14-day maximum lifetime**. It returns a fresh five-minute access token for the same session, without refresh rotation. Reusing a valid refresh does not create a new session or extend the original expiry. This deliberately preserves the existing Android refresh response contract. The server stores only the refresh-JTI digest. Refresh rotation/reuse detection is a possible later hardening measure, not a feature claimed here.

Session issuance, refresh, logout, remote revocation and logout-all acquire the **user row first, then session row(s)** inside transactions. Refresh winning a race can mint an access JWT; a subsequently committed logout still makes that JWT unusable. Logout winning the race prevents refresh. Password issuance also compares the freshly locked password hash with the account that just authenticated, preventing a stale successful password check from issuing a session after a reset. Existing doctor-review user-before-doctor lock ordering is preserved.

`SessionAudit` records issuance, refresh and revocation reasons/timestamps. Model-instance edits/deletion are rejected; there is no public audit-write API. This is application auditability, not a tamper-proof ledger: privileged SQL/QuerySet operations and database administrators remain trusted. Audit retention and archival need an operational policy before public release.

```mermaid
stateDiagram-v2
    [*] --> Active: Credentials checked; user locked; session issued
    Active --> Active: Valid refresh; same sid; fixed absolute expiry
    Active --> Revoked: Logout / remote revoke / logout-all
    Active --> Revoked: Password hash changed / account disabled
    Active --> Expired: Absolute expiry reached
    Revoked --> Denied: Access or refresh replay
    Expired --> Denied: Access or refresh replay
    Denied --> [*]
```

### Password, suspension and multi-device policy

- A successful password change, administrative password reset, or saved password-hash change revokes **all JWT sessions**, including the requesting device and both patient/doctor sessions for that account. A fresh login is required. Incorrect/weak password changes return 400 and leave sessions intact.
- Model-saved account deactivation also permanently revokes existing sessions; reactivation does not revive them. Bulk administrative `is_active` writes bypass signals and must not substitute for the audited account-management process.
- Doctor suspension removes clinical access immediately through the existing server-side permission/assignment checks. It does not prevent reading one's own suspended profile or permit self-verification. Review, revision, approval and PDF-freshness rules remain those of Phases 2–4.
- Logout revokes one session; logout-all revokes every JWT session for that user. A user can list and remotely revoke only their own sessions. Session purpose is metadata, never a substitute for doctor authorization.
- These endpoints govern application **JWT sessions**. The separate Django admin cookie-session mechanism is unchanged; password changes also retain Django's normal session-auth-hash behavior.

## API contract

All paths below are relative to `/api/auth/`. Auth responses have `Cache-Control: private, no-store`. No token values or password examples are included in this report.

| Method / path | Authorization / request | Result |
|---|---|---|
| `POST register/`, `POST login/` | Existing identifier/password contract | Existing response fields, now session-bound JWTs. Doctor login remains `/doctor/login`, with a separate doctor-purpose session. |
| `POST token/refresh/` | Signed refresh in JSON `refresh`; no access JWT required | 200 with `access`; 401 for unusable credentials. Missing/structurally invalid JSON fields remain 400. |
| `POST logout/` | Signed refresh in JSON `refresh` | 204, including an already-revoked matching session; 401 for invalid/expired credentials. It cannot revoke another session by supplying only its UUID. |
| `POST logout-all/` | Current access JWT | 204; all account JWT sessions revoked. |
| `GET sessions/` | Current access JWT | Latest 100 own session metadata rows: id, purpose, created/expiry/revoked times, reason. No token digest/password stamp. |
| `POST sessions/{uuid}/revoke/` | Current access JWT; target must belong to caller | 204, or 404 for an absent/foreign UUID. |
| `POST password/change/` | Current access JWT; `current_password`, `new_password` | 204 after password validation and all-session revocation; 400 on validation errors. |

## Android credential and lifecycle design

`AuthTokenStore` now persists an authenticated ciphertext envelope rather than plaintext JWT fields. Each role has a separate non-exportable AES-256 key generated through `KeyGenerator` / `AndroidKeyStore` with `KeyGenParameterSpec`. Platform `Cipher("AES/GCM/NoPadding")` supplies a random 12-byte IV and verifies a 128-bit tag. Associated data binds the envelope to package, preference namespace, backend origin and session epoch. There is no custom cipher and no new dependency on deprecated Security Crypto APIs. Hardware backing depends on the device; non-exportability was tested, and hardware/StrongBox backing is not universally claimed. [Android Keystore](https://developer.android.com/privacy-and-security/keystore), [Android cryptographic recommendations](https://developer.android.com/privacy-and-security/cryptography).

The token pair and revocation queue are encrypted together. The session epoch and a storage-reset-warning deadline are non-secret metadata. Store access is synchronized across instances in the app process. Login/refresh use atomic compare-and-replace against the captured pair/epoch. Logout changes the epoch before late responses can save credentials. Request tags and auth DTO string representations redact credentials. Existing Retrofit, OkHttp authenticator, JWT architecture and separate patient/doctor stores are reused.

Both credential preference files are excluded by `backup_rules.xml` and by **both cloud-backup and device-transfer** sections of `data_extraction_rules.xml`. Missing/restored/deleted/invalidated keys, malformed ciphertext, authentication-tag failures and invalid vault data erase local credentials, reset the role key/epoch, clear private patient caches where appropriate and require a fresh login. There is no plaintext fallback. The phone tests exercise actual key deletion and an injected `KeyPermanentlyInvalidatedException`; they do not change the owner's lock credentials to induce hardware invalidation.

### Upgrade and sign-out behavior

1. Existing plaintext access credentials are discarded. An existing refresh is used only to populate the **encrypted revocation outbox**, then removed from plaintext preferences in the same committed edit. It is never adopted as an authenticated session. The next session requires login. This also revokes session-bound credentials that an older client might have obtained during a staged rollout.
2. Logout immediately removes the active local pair and private caches, rotates the epoch, and commits the refresh into the encrypted outbox. A background call sends it to the real logout endpoint. A 204, or a 401 proving that credential is unusable, removes that entry.
3. A connection interruption leaves sign-out **pending**, visibly stated in the app. The queue survives restart; app resume and an explicit retry drain it. The queue is bounded at 32 pending sessions per role; login cannot silently overwrite a full queue. This implementation does not promise network delivery while the application never resumes.
4. Offline logout cannot instantly revoke a server session. Access lasts at most five minutes, but a copied refresh can remain usable until server revocation or its absolute expiry. Use another connected session's logout-all/remote-revoke endpoint when necessary.
5. If a key/storage failure destroys the encrypted outbox, local credentials still fail closed, but the client cannot recover the refresh needed for remote logout. A non-secret warning remains for the maximum 14-day lifetime and directs the user to sign into each affected account and use **Account security → Sign out all devices**. The warning does not falsely claim server confirmation. The same fail-closed handling applies if re-encrypting logout state fails.

Patient logout/switch removes cached owner-specific profile/assessment/report/onboarding preferences, private PDF/share artifacts and staged document/booking data; unscoped legacy patient caches are also cleared. A missing owner during credential recovery causes patient-partition cleanup rather than attributing old data to a new login. Doctor logout clears doctor UI state and its own store without deleting the separately signed-in patient's session. Server records and user-exported public documents are retained. Local-only answers/completion state can need re-entry after explicit logout; app restart/ordinary refresh preserves the active account's state.

Patient dashboard profile and doctor workspace expose account-security controls for password changes and signing out all devices. Password fields are transient, masked, not saveable, and use password keyboard options without autocorrection. A confirmed all-session action also clears the other role's local store if it belongs to the same account. Old callbacks cannot overwrite a newer login's state.

## Verification and evidence

Evidence is retained under [`build/phase5-session-20261107`](../build/phase5-session-20261107/). Intermediate reruns are not added to final suite totals.

| Final verification scope | Tests | Passed | Failed/errors | Skipped |
|---|---:|---:|---:|---:|
| Django + agent-engine + prior review/PDF/doctor regressions | 720 | 715 | 0 | 5 |
| Android JVM, normal debug configuration | 401 | 401 | 0 | 0 |
| Physical device session/storage/restart checks | 16 | 16 | 0 | 0 |
| Physical doctor workflow regression | 1 | 1 | 0 | 0 |
| Owned HTTP concurrent refresh/logout scenario, 12 synchronized rounds | 1 | 1 | 0 | 0 |
| **Total** | **1,139** | **1,134** | **0** | **5** |

The [backend result](../build/phase5-session-20261107/backend-verified.json), [suite request](../build/phase5-session-20261107/backend-verified-request.json) and [full log](../build/phase5-session-20261107/backend-verified.log) cover registration/login, real bound JWT authentication, text/native scoring contracts, real local graph/RAG smoke, draft generation/PDF, approved-PDF authorization, review freshness/revisions/history, doctor credentials and suspension, patient isolation, and voice/document regressions. All five skips are live OCR cases: the external OCR interpreter/checkout is missing. Model-free voice HTTP/parser integration passes; live microphone/ASR/TTS and live OCR were not newly qualified by this phase.

The 36 targeted auth tests are included in the backend total, not counted twice. They cover true signed JWT replay, legacy-token rejection, malformed claims/identifiers, foreign session revocation, multiple sessions, all-session logout, password change/reset, bulk-password stamp fallback, deactivation/reactivation, user deletion/audit preservation, uncacheable auth responses, uniform errors, and revoked-token denial through voice/documents/reports/doctor routes. Four concurrency cases use actual PostgreSQL connections/row locks. The session migration test un-applies/re-applies the additive schema in a disposable test database and preserves an existing synthetic account.

The separate [HTTP race test](../build/phase5-session-20261107/http-session-races.json) uses the real threaded Django HTTP server. Across 12 synchronized refresh/logout rounds, refresh won once and received an access token; logout made that token unusable. In 11 rounds logout won and refresh returned 401. Every old access/refresh replay was denied; a second session survived single-device logout and was then explicitly revoked. This is one scenario, not 12 additional unit-test passes.

[Android unit results](../build/phase5-session-20261107/android-unit.json) retain 51 suites and [XML](../build/phase5-session-20261107/android-unit-xml/). New tests use real platform-compatible JCE AES-GCM and exercise random IVs, namespace authentication, corrupted/missing keys, legacy migration, storage-write failure, late refresh/login, simultaneous logins, bounded offline queues, transport/redirect behavior and backup exclusions. Fake preferences/network isolate these tests; they do not establish hardware Keystore behavior.

### Physical-device scope

The authorized **CPH2619, Android API 35**, uses the isolated package `com.vedamrit.stabilizationtest.phase5session`; the normal installed app was not replaced. APKs disable draft preview, target only the owned loopback Django service through ADB reverse, and have recorded [hashes](../build/phase5-session-20261107/android-apks.json). The phone was unlocked by the user. Its original stay-awake setting was recorded for restoration.

- Eight new [Keystore/storage cases](../build/phase5-session-20261107/session-and-keystore.log): actual non-exportable AndroidKeyStore key; ciphertext XML; key deletion and recovery; injected permanent invalidation; damaged vault; plaintext upgrade; late refresh after logout; independent role keys; private owner-cache erasure/isolation. Existing token-store regressions add four cases.
- One existing offline-startup test uses a genuinely unreachable local test socket, confirms protected entry is blocked while credentials are retained, then restores the same socket and verifies explicit retry. This simulates a transport outage without changing the user's Wi-Fi/mobile settings.
- One [real session/UI scenario](../build/phase5-session-20261107/android-session-device.json): register/login → encrypted persistence → real API access → explicit refresh/store recreation → logout → old access/refresh replay denied while another session survives → Compose password change → all sessions denied → new-password login → Compose logout-all → second session denied.
- Two separate instrumentation invocations, with a force-stop in between, [restore an encrypted real session](../build/phase5-session-20261107/android-process-restart.json) in different process IDs, refresh it and access Django, then revoke it. No password is persisted for the second process.
- One [real doctor-workflow regression](../build/phase5-session-20261107/android-doctor-device.json): Compose doctor registration → native credential picker/upload → pending submission → independently authorized synthetic verification → expired access/real refresh → assigned report list → approve/reject/revise → preserved two-version history → patient-approved PDF → suspension denies clinical access and invalidates PDF entitlement. It also runs all 53 native assessment questions/scorers and three real local graph/RAG generations. Patient setup/status/download use real Android repositories/APIs; this does not claim tapping every patient screen.

All **17 distinct physical test cases** pass; the [instrumentation index](../build/phase5-session-20261107/android-instrumentation.json) identifies each case and its log. The final doctor retry's nonce matches its [run record](../build/phase5-session-20261107/device-run.json); earlier session/restart cases retain their separate first-run nonce. The [approved artifact checks](../build/phase5-session-20261107/pdf-inspection.json) confirm 56,656 bytes, ten pages, matching SHA-256 and the approved/version label on every page. Android `PdfRenderer` also opened it. The [review screenshot](../build/phase5-session-20261107/phase5-review-ui.png) was visually inspected and is readable in the captured viewport. The saved PDF predates suspension; the subsequent server request correctly returned 409.

Device tests use synthetic identities and an independently authorized synthetic verifier. They do not establish real professional credentials, physical multi-device interoperability, API 24–34 behavior, a cloud-backup round trip, a real device-transfer operation, biometric enrollment invalidation, release signing/TLS or every outer-app navigation screen.

### Diagnostics retained separately

An early auth test returned 403 for invalid refresh because DRF had no authentication challenge on that public endpoint. The endpoint now advertises a Bearer challenge and the final signed-JWT tests verify 401. Early Android compile failures were test/constructor compatibility and an ambiguous generic test response; both were corrected.

Running JVM fixtures with the physical build's `AGENTIC_DRAFT_PREVIEW=false` produced 12 expected fixture-contract failures among 400 cases. Those existing draft/presentation fixtures require the normal debug configuration; the separate normal-debug run passes all 401 final cases. The physical build remains preview-disabled. [Variant diagnostic](../build/phase5-session-20261107/android-unit-device-config-failures/), [final JVM log](../build/phase5-session-20261107/android-unit-final.log).

The first doctor device attempt passed credentials/verification, expired-access refresh, native scoring and three real RAG generations, then its immediate Compose click found no hierarchy. The [failed attempt](../build/phase5-session-20261107/doctor-attempt-1/doctor-regression.log) is retained. The helper now waits for the target screen before interacting; the [final retry](../build/phase5-session-20261107/doctor-regression.log) passed the complete scenario. This is a test-synchronization repair; no clinical backend rule was weakened. A driver preflight also initially treated the expected “package absent” return code as an error; it was fixed before installation and is retained separately. Intermediate failures are disclosed here and are not additional final passing cases.

## Migration, rollout and rollback safety

New migration: `apps/authentication/migrations/0001_initial.py`, depending on `AUTH_USER_MODEL`. It adds `AuthSession`, `SessionAudit` and the `(user, revoked_at)` index. It does not adopt old JWTs or rewrite patient/report data. Previous Phase 2/3 agentic migrations 0004/0005 and Phase 4 doctor migration 0003 remain required. All were applied to the owned disposable cluster; `makemigrations --check --dry-run` reports no drift. The [migration log](../build/phase5-session-20261107/migrate-owned-primary.log) and [migration check](../build/phase5-session-20261107/migration-check.log) are evidence, not an authorization to migrate the configured database.

For a future approved rollout:

1. Back up the intended database, inspect `migrate --plan`, confirm dependencies, and rehearse with a disposable copy. Apply the additive schema before the new authenticator serves traffic.
2. Coordinate all API workers and the Android upgrade. Old workers using stateless authentication must not remain in the serving pool. Old unbound JWTs deliberately require fresh login. Older APKs cannot gain encrypted storage/server logout until upgraded.
3. Use release HTTPS, protect the signing key and `SECRET_KEY`, and retain session/audit data. Verify logout/refresh replay and doctor suspension through the actual release route. None of these deployment actions was performed here.
4. Schema rollback can remove the new tables, but it removes revocation evidence. **Do not roll traffic back to stateless JWT authentication with the same signing key:** doing so could re-enable previously revoked signed tokens. A security-preserving rollback requires a reviewed replacement JWT signing key, forced reauthentication, coordinated workers/clients and retained audit evidence. This was not executed.
5. An older APK cannot interpret the new ciphertext envelope; it requires login. Downgrade does not restore removed plaintext fields. Backups/device restores do not carry the credential stores or exportable Keystore material; restored/corrupt envelopes fail closed.

## Files modified

The [62-file source manifest](../build/phase5-session-20261107/phase5-source-manifest.json) and [task-only patch](../build/phase5-session-20261107/phase5-changes.patch) identify every modified/new source, test, migration and report against the pre-task 458-file snapshot. Historical reports and unrelated dirty work were not rewritten. `git diff --check` passed; Windows LF/CRLF conversion notices are informational.

- Backend auth: new models, migration, session/issuer service, authenticator, password/deactivation signals, session API views/routes and security/concurrency/migration tests; existing registration/login use the bound issuer.
- Integration: SimpleJWT/default-auth settings; doctor issuer/public auth views; explicit doctor/voice/medical-document JWT authenticator declarations. Existing synthetic JWT fixtures now use the bound issuer instead of minting tokens that intentionally have no session. No production auth bypass was added to keep old tests passing.
- Android: `CredentialCipher`, encrypted `AuthTokenStore`, `SessionRevocations`, `SessionCacheCleaner`, session API/control UI, existing API client/interceptor/refresh authenticator, patient auth repository/ViewModel, doctor repository/DTOs, activity resume hook, dashboard/doctor controls, redacted auth DTOs, both backup-rule resources.
- QA: JVM session-security tests; real Keystore/session/restart instrumentation; isolated constructors in existing token/booking tests; narrow opt-in package guards and readiness waits in existing device regressions.

### Reproduction and cleanup

From the project root, the final JVM command was:

```powershell
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' :app:testDebugUnitTest
```

The device APK command uses a different configuration and runs no JVM fixtures:

```powershell
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' '-PstabilizationUiTest=true' '-PagenticApiBaseUrl=http://127.0.0.1:8000/' --init-script build/phase5-session-20261107/device.init.gradle :app:assembleDebug :app:assembleDebugAndroidTest
```

The retained [owned runtime](../build/phase5-session-20261107/runtime.py), settings/JSON runner, [backend request](../build/phase5-session-20261107/backend-verified-request.json), [device driver](../build/phase5-session-20261107/device_session_runner.py), and [HTTP race script](../build/phase5-session-20261107/live_session_races.py) define the exercised scope. The runtime refuses an existing PG data directory and bypasses the configured `.env`; copy its harness/settings into a fresh `build/phase5-session-<newstamp>` directory for a new run. The device driver requires the owned-server proof, disposable migration/seed gates, exact isolated APK identity and an unlocked phone. It permits reinstallation only with its recorded ownership and `--retry-owned`. The final retry used `--retry-owned --doctor-only`; already-passed session/restart cases were not recounted.

[Cleanup verification](../build/phase5-session-20261107/cleanup.json) confirms the owned HTTP server/PostgreSQL cluster stopped, owned ports closed, owned ADB reverse removed, temporary fixture/expired JWT removed, plaintext JWT fields absent, isolated app stopped, and original device power setting restored. Before stopping the cluster, [all 42 owned synthetic server sessions were revoked](../build/phase5-session-20261107/server-session-cleanup.json), including four unused active registration/verifier sessions. The isolated APK and synthetic data are retained for review; its credentials no longer authorize the stopped test service. Only task-owned services/device state were changed, and the configured PostgreSQL listener remains untouched.

## Remaining risks and Phase 6 recommendation

Offline sign-out and destroyed refresh credentials have the explicit confirmation limits above. Outbox delivery requires the app to resume or an explicit retry. Key-loss warnings intentionally remain for the maximum credential lifetime, even after the user has taken remedial action. Plain clinical cache encryption, public-export recall, rooted-device defenses, biometric gates and screenshot protection are separate controls, not delivered by token encryption.

No production penetration test, real council verification, release-HTTPS/device matrix, cloud restore/transfer round trip, real second phone, or live OCR/microphone/model qualification was performed. Existing dependency declaration/runtime drift remains; packages were not silently upgraded. Authentication rate limiting, abuse/replay monitoring, session-audit retention/archival, credential-recovery operations and minimum-client upgrade policy require release qualification. Direct privileged SQL is outside the normal audit signal path. The independently authenticated Django admin cookie surface remains separate.

**Recommended next task:** a release authentication-security acceptance pass over HTTPS, starting with rate limiting and monitored session-revocation/recovery procedures. Review this report and its remaining limits first. **No Phase 6 implementation or deployment has begun.**
