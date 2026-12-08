# VedAmrit Phase 6 — Release authentication hardening

**Date:** 8 November 2026, Asia/Calcutta. Analysis began late on 7 November; the evidence directory retains that start date. **Status:** controlled Phase 6 acceptance passed, with the public-release prerequisites and limitations below. **Phase 7 has not started.**

**Final verification: 1,185 passed, 0 failures/errors, 5 skipped; 1,190 tests/scenarios/checks.** This includes a non-debug Android artifact on the authorized phone, real HTTPS client/backend workflows, shared PostgreSQL rate limits and a signing-key cutover. It does not certify a public deployment, production signing identity, clean installation of every manifest dependency, or absolute prevention of account enumeration.

Reviewed the [Phase 1](VEDAMRIT_PHASE_1_BASELINE.md), [Phase 2](VEDAMRIT_PHASE_2_REVIEW_INTEGRITY.md), [Phase 3](VEDAMRIT_PHASE_3_APPROVED_PDF.md), [Phase 4](VEDAMRIT_PHASE_4_DOCTOR_WORKFLOW.md), [Phase 5](VEDAMRIT_PHASE_5_SESSION_SECURITY.md) and [roadmap](VEDAMRIT_DEVELOPMENT_ROADMAP.md) reports. The Phase 4 file is directly under `docs`, without an intervening directory. Existing dirty work and historical reports were preserved. All writable database work used a separately initialized PostgreSQL cluster on **127.0.0.1:63428**, not the configured database. No deployment, publication, real patient data, production credentials or configured-database migrations were involved.

## Threat model and changes

| Confirmed weakness / threat | Implemented control | Boundary |
|---|---|---|
| Any peer could assert HTTPS with `X-Forwarded-Proto`. | An explicit proxy-CIDR boundary strips unvalidated forwarding headers, validates Host, and accepts only a single overwritten client IP/scheme from trusted peers. | Backend network isolation and correct edge configuration remain mandatory. |
| No shared budgets protected login, registration, refresh or credential submission. | Atomic PostgreSQL counters enforce source and target limits across workers; storage failure denies authentication with 503. | Application throttling is not volumetric DDoS protection. |
| Registration revealed duplicate email, phone or medical registration; unknown patient login skipped password hashing. | Generic 202 registration acknowledgements, no registration JWT/profile disclosure, dummy hash work and normalized alias-aware login budgets. | Immediate registration followed by login remains a membership inference channel; see remaining risks. |
| Some API clients followed redirects; release HTTPS relied mainly on build/platform settings. | Request-time HTTPS/origin/query policy, redirect rejection, explicit release cleartext denial and system-CA trust. | No certificate pinning or public-host certificate qualification is claimed. |
| JWT signing used the Django secret by default; no explicit release profile rejected unsafe setup. | Independent required release keys, HS256 policy, secure cookies, required HTTPS and startup validation. | Rotation is a coordinated hard cutover, not seamless multiple-key acceptance. |
| Installed Django 5.1.4 was an unsupported release line. | Qualified Django 5.2.19 and the declared authentication stack in a task-owned import overlay; reject older/unqualified release runtimes. | Original virtual environments were not replaced; remaining dependency drift still needs a clean deployment qualification. |
| Access/error logging could include credential-bearing URLs or exception context. | Safe release request-log filtering and scope-only abuse events; proxy example omits URLs, query strings, identities and bodies from access logs. | Actual hosting, database and external-service log policies must also be reviewed. |

Phase 5 session UUID/state checks, fixed refresh expiry, password-change revocation, Android Keystore/AES-GCM storage and epoch/CAS isolation remain in place. Phase 2–4 assignment, verification, content freshness, lineage, approval and PDF checks were not bypassed.

## Qualified authentication runtime

The original environment still reports **Django 5.1.4**. That line no longer receives security fixes; the official supported-version table lists Django 5.2 as LTS. [Django supported versions](https://www.djangoproject.com/download/#supported-versions).

The final backend and HTTPS integration use:

| Package | Qualified version |
|---|---|
| Django | **5.2.19** |
| Django REST Framework | **3.18.3** |
| SimpleJWT | **5.5.1** |
| PyJWT | **2.15.1** |

These four packages were installed only under `build/phase6-release-20261107/python-overrides`; other dependencies came from the existing backend interpreter. Recorded import paths establish which implementations ran. `pip check` reports no broken requirements in that context. Django's manifest/constraint now select 5.2.19; the other three versions already match their declarations. [Runtime provenance](../build/phase6-release-20261107/supported-runtime.json), [configuration checks](../build/phase6-release-20261107/configuration-checks.json).

This is an isolated compatibility qualification, **not a clean full-manifest installation**. The original Python environment, configured `.env` and database were not upgraded. Release settings require the qualified Django 5.2 LTS line at patch 5.2.19 or newer and minimum qualified authentication-library versions. An older environment cannot silently start the non-debug release profile. Ordinary local debug mode remains available, subject to the pending migrations.

## HTTPS and proxy boundary

Android's main manifest explicitly denies cleartext. Its release network security resource trusts **system certificate authorities only**. Debug has a separate manifest/resource permitting development networking; that resource and booking debug asset are absent from the inspected release APK. Release URL validation rejects HTTP, loopback configuration and embedded credentials/query/fragment data. Both application and hospital-discovery origins use the explicitly supplied release HTTPS URL.

`ApiTransportPolicy` runs inside the existing `ApiClient`. It rejects release HTTP, foreign origins, URL user information and credential query parameters before transmission. API clients do not follow HTTP or HTTPS redirects. Authentication keeps one bounded transport attempt; a 429 is surfaced for safe manual retry, and network/TLS failures retain existing credentials rather than declaring them revoked. Default TLS trust and hostname verification remain intact: no production trust-all manager, custom permissive verifier or TLS downgrade was added. [Android network security configuration](https://developer.android.com/privacy-and-security/security-config).

The backend's `TrustedTransportMiddleware` precedes `SecurityMiddleware`. It:

- Uses the actual socket peer unless that peer belongs to `AUTH_TRUSTED_PROXY_CIDRS`.
- Removes forwarding metadata from untrusted requests, including forwarded host and scheme claims.
- Requires a trusted edge to **overwrite**, not append, one valid client IP and one lowercase `http`/`https` scheme; ambiguous chains are rejected.
- Validates `ALLOWED_HOSTS` even when a view never builds an absolute URL.
- Rejects credential query parameters and rejects insecure API/doctor/admin POSTs without replaying their bodies through a redirect.
- Updates the validated WSGI/ASGI scheme while leaving `SECURE_PROXY_SSL_HEADER=None`.

The release profile enables HTTPS redirection for appropriate requests, secure/HttpOnly session and CSRF cookies, clickjacking protection and content-type protection. Trusting proxy metadata requires an independently enforced network/proxy boundary, consistent with [Django's proxy guidance](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header).

**HSTS stays off by default.** A nonzero `DJANGO_HSTS_SECONDS` requires explicit `DJANGO_HTTPS_VERIFIED=true`; include-subdomains and preload remain false. Verification must cover the real intended domain before an operator enables it. The controlled `check --deploy` has zero errors and one intentional `security.W004` warning for HSTS remaining off. Unit tests cover disabled/enabled secure-response behavior and refusal of unverified enablement. [Deploy check](../build/phase6-release-20261107/release-deploy-check.log).

[`backend/deployment/nginx.release.example.conf`](../backend/deployment/nginx.release.example.conf) is a review template, not a deployed proxy. It rejects cleartext API/doctor/admin requests, uses TLS 1.2/1.3, overwrites forwarding headers, denies legacy certificate media and logs only opaque request ID, method, status and duration. A real `nginx -t`, actual firewall/bind configuration, certificate issuance/renewal and hosting error-log review remain deployment prerequisites. Nginx was not installed or deployed by this task.

## Shared authentication rate limits

The new `AuthRateBucket` table stores **keyed HMAC identifiers, counts and window expiry**; it stores no raw IP address, identifier, password, JWT or medical data. Database time determines the windows. Transactions, ordered inserts and `SELECT FOR UPDATE` serialize first-use and increments across worker connections. IP budgets are consumed before allocating target buckets, so a throttled source cannot create unlimited new account rows by changing identifiers.

This deliberately avoids process-local counters and the documented race characteristics of DRF's built-in cache throttles. [DRF throttling](https://www.django-rest-framework.org/api-guide/throttling/).

| Operation | Source-IP budget | Target budget |
|---|---|---|
| Patient/doctor login | 30/minute and 300/hour | 5/15 minutes per account; doctor phone/email and patient login aliases share the target budget |
| Patient/doctor registration | 10/hour | 3/hour per normalized registration email |
| Token refresh | 180/minute | 120/minute per account; 60/minute per signed session |
| Logout by refresh | 180/minute | 120/minute per account; 60/minute per signed session |
| Session list, remote revoke, logout-all | 90/minute | 30/minute per account |
| Password change; administrative password change/reset | 20/hour | 5/hour per acting authenticated account where available |
| Doctor profile/credential update | 60/hour | 20/hour per doctor account |
| Doctor credential submission | 20/hour | 5/hour per doctor account |
| Django admin login | 20/5 minutes | 5/15 minutes per normalized username |

All attempts consume budgets, including successful authentication. Invalid refresh credentials receive only an IP budget; a verified signature supplies account/session identity for additional budgets, but never grants access without Phase 5 state checks. Requests over quota receive **429 and numeric `Retry-After`**. Android does not automatically retry 429 or clear valid credentials because of throttling. Missing/unavailable shared storage returns **503**, with no fallback to an unprotected local counter.

Fixed windows can admit approximately twice a budget across a boundary. Quotas can affect shared NATs and legitimate frequent logins; attackers can also consume a target's temporary budget. There is no permanent account lockout. Tune from measured traffic, keep support/recovery available, and add edge connection/volume protection. The current values are reviewed development defaults, not measured production capacity limits.

Schedule `purge_auth_rate_limits` first without arguments to inspect expired counts, then with `--execute` under an approved operations policy. It deletes only expired counters with a one-hour grace. Database privileges, retention, monitoring and capacity are required; **no Redis or other new external rate-limit service is needed**. Rotating `AUTH_RATE_LIMIT_KEY` resets identity budgets, so do not rotate it casually with every worker restart.

## Enumeration, request validation and API compatibility

`POST /api/auth/register/` and `POST /doctor/register` now return the same **202 `{message: ...}`** for new and duplicate valid details. They issue no JWTs and reveal no doctor/profile ID, verification status or duplicate email/phone/registration field. Input-format and password-policy errors remain 400. Duplicate races retain the generic outcome; existing accounts are never overwritten. Patient login now performs dummy password-hash work for missing identities. Invalid, inactive and unknown login cases have matching public errors.

Android handles 202 without expecting tokens, shows a neutral continue-to-sign-in message, and uses the unchanged login contract to obtain a session. Existing synthetic setup/tests now log in after registration and inspect doctor identity only through the authorized profile API. **Older clients expecting registration JWTs/profile IDs need an upgrade.** This intentional compatibility change removes the direct disclosure instead of returning fake credentials or weakening verification.

There is **no self-service password-reset API**. It remains disabled/404; no insecure email reset or activation mechanism was invented. Existing password-change and administrative reset paths are throttled. Administrative changes retain Phase 5's password-hash/session revocation behavior.

**Remaining enumeration limit:** successful registration still creates an immediately usable account to preserve the existing journey. A chained registration-then-login experiment can therefore infer whether an email was previously occupied. Generic responses and budgets reduce direct disclosure and probing, but are not absolute membership privacy. Before unrestricted public self-registration, add trusted email enrollment/recovery or operate a supervised enrollment process. That feature is not implemented or claimed in this phase.

## JWT, session and logging controls

Release uses an independent random `JWT_SIGNING_KEY` and explicit HS256; it rejects reuse of the Django secret. A separate `AUTH_RATE_LIMIT_KEY` protects quota identities. Generate high-entropy values through a secret manager; configured minimum string lengths do not prove entropy. [SimpleJWT signing-key guidance](https://django-rest-framework-simplejwt.readthedocs.io/en/stable/settings.html#signing-key).

Five-minute access, absolute 14-day refresh expiry, server session binding, revocation, password stamps, active-account checks and doctor authorization remain unchanged. No raw JWT is added to session/audit/rate tables. Release request logging drops URLs, query strings, arbitrary arguments and exception context; abuse events contain only fixed event/scope labels. Upstream application-server access logs, proxy error logs and external service/database logging must follow the same privacy policy; Django filtering cannot sanitize an independently configured infrastructure logger.

Rotation policy is a **hard signing-key cutover**: stop serving old workers, replace the JWT key, start the qualified workers, require fresh login and verify old access/refresh rejection. Keep the Django/rate identity keys stable unless separately rotating them deliberately. There is no overlapping `kid` key ring or automatic refresh-token reuse detection. The [owned HTTP cutover](../build/phase6-release-20261107/http-key-rotation.json) rejected old access and refresh signatures and accepted a new login on the qualified stack. It held old JWTs only in process memory. The JWT unit test independently rejects key-A signatures with key B.

Rollback must retain session checks. Returning to stateless authentication or re-enabling an old compromised key can revive credentials; use a reviewed replacement key, forced reauthentication and a coordinated worker/client rollback. Password-hasher upgrades can also invalidate existing sessions through the documented Phase 5 stamp policy. Offline sign-out and lost-key revocation-confirmation limitations from Phase 5 still apply.

## Final test results and evidence

Evidence is in [`build/phase6-release-20261107`](../build/phase6-release-20261107/). Counts below use one final result per scope; overlapping diagnostic runs are excluded.

| Scope | Tests/checks | Passed | Failed/errors | Skipped |
|---|---:|---:|---:|---:|
| Qualified Django/agent-engine/review/PDF/voice/document regressions | 754 | 749 | 0 | 5 |
| Android normal-debug JVM regressions | 401 | 401 | 0 | 0 |
| Android release-mode JVM TLS and real HTTPS integration | 19 | 19 | 0 | 0 |
| Physical non-debug release artifact | 12 | 12 | 0 | 0 |
| Negative release-build configuration guards | 3 | 3 | 0 | 0 |
| Owned signing-key HTTP cutover | 1 | 1 | 0 | 0 |
| **Total** | **1,190** | **1,185** | **0** | **5** |

- [Final qualified backend JSON](../build/phase6-release-20261107/supported-backend-verified.json), [log](../build/phase6-release-20261107/supported-backend-final.log), [runtime provenance](../build/phase6-release-20261107/supported-runtime.json). The 34 added security/configuration/migration cases are included in 754. They test source/target quotas, login aliases, concurrent first-use/admission with independent PostgreSQL connections, spoofed headers, malformed proxy metadata, privacy, administrative paths, storage failure, migration preservation, host/query rejection, HSTS, safe logs and qualified startup. Unit concurrency tests freeze only their test clock to avoid a real window-boundary flake. Production uses database time.
- Five skips are the same unavailable live OCR checkout/interpreter cases. Passing voice/document contracts do not qualify live OCR, microphone accuracy or unavailable model/service assets. The default Django test DB is PostgreSQL; some engine smoke cases use their own isolated SQLite/in-memory databases. Real local graph/RAG smoke cases remain enabled.
- Android [debug results](../build/phase6-release-20261107/android-debug-tests.json) retain 51 suites. [Release results](../build/phase6-release-20261107/android-release-tests.json) and the [final release log](../build/phase6-release-20261107/android-release-final.log) cover default-client valid TLS, trusted-chain hostname mismatch, expired trusted leaf, untrusted certificate, credential-query/origin rejection, redirects, 429 retry behavior and generic registration.
- The release HTTPS bridge forwards only to the owned non-debug backend, overwriting trusted forwarding metadata exactly as required. A private test root is trusted **only in the test JVM**, with properties restored afterwards. It does not modify Windows/Android trust or add a production client override.
- The [real release HTTPS workflow](../build/phase6-release-20261107/release-tls-workflow.json) registers and signs in synthetic patients/doctors, uploads synthetic credentials, submits and independently verifies them with an authorized synthetic verifier, runs all 53 native scorers, retrieves real local RAG evidence, generates a report, assigns a doctor, revises to version 2, rejects a stale approval, approves the current version, downloads a PDF, rejects cross-patient/role access, and enforces suspension/PDF invalidation. Separate cases check refresh, logout replay, password-change, multi-session revocation and concurrent login/refresh followed by revocation over verified TLS. This does not certify real professional credentials or external generative-LLM services.
- [Build guards](../build/phase6-release-20261107/release-build-guards.json) verify expected build rejection for HTTP, loopback HTTPS configuration and embedded URL credentials. They are passing negative checks, not product build failures.
- [Configuration checks](../build/phase6-release-20261107/configuration-checks.json) show no migration drift, the applied auth migration chain, no broken package requirements and a successful deploy check with only the intentional HSTS warning.

### Physical release artifact

The authorized **CPH2619, Android API 35** ran `com.vedamrit.releasesecuritytest.phase6` with **`DEBUG=false` and no debuggable flag**. It was built as release, signed with a generated local test identity and never published. [APK hashes](../build/phase6-release-20261107/android-release-apks.json), [artifact inspection](../build/phase6-release-20261107/release-artifact-inspection.json), [signing verification](../build/phase6-release-20261107/release-signing.log).

Inspection resolved the compiled resource table rather than assuming resource filenames survived packaging. The artifact denies cleartext, trusts system CAs, contains the intended safe HTTPS origin, and excludes debug routing resources/assets. No production trust-all manager, permissive hostname verifier or secret-debug logger was found in application networking source.

[Twelve device cases passed](../build/phase6-release-20261107/android-release-device.json): four release configuration/platform HTTP/TLS cases plus eight real AndroidKeyStore storage/recovery/isolation cases. Bare OkHttp was denied cleartext by the actual platform policy, independently of Retrofit's factory check. An untrusted local TLS endpoint produced a safe visible error while preserving existing encrypted credentials. The controlled endpoints received **zero cleartext HTTP requests and zero HTTPS application requests** during these negative checks. [Counters](../build/phase6-release-20261107/device-transport-counts.json), [instrumentation log](../build/phase6-release-20261107/device-instrumentation.log).

Actual Keystore non-exportability, encrypted XML, missing/deleted keys, injected permanent invalidation, corruption, plaintext migration, late-refresh logout protection, separate roles and private-cache isolation were exercised in the non-debug target UID. Hardware/StrongBox backing is not universally claimed. A public-CA positive Android connection, API 24–34/36 matrix, real cloud/device restore, real second phone, production signing and every outer-app screen remain unverified. Positive full HTTPS flows used release-mode JVM code; the phone did not install the test CA or bypass certificate validation.

### Diagnostics retained separately

Initial TLS positives correctly rejected a local Docker reverse-DNS alias absent from the certificate. Using an explicit certificate-matching loopback address fixed the harness without weakening TLS. A subsequent HTTPS generation probe's bridge used a ten-second default read timeout; the genuine cold generation outlived it, and the preserved generation ID returned 202 on replay. Increasing only the test bridge's read timeout allowed the full workflow to finish normally.

The first broad backend run had one failed import-only voice probe because non-debug startup now requires the validated release profile. That serverless probe explicitly uses test/debug mode; production validation remains enforced. Corrected legacy and qualified-stack runs then passed. The first key-cutover readiness probe used the wrong URL and saw 404; its corrected `/api/auth/sessions/` probe passed. Initial artifact-parser assumptions about optimized XML filenames/boolean formatting were also corrected. Diagnostic logs/XML remain under the evidence directory; these attempts are not added to final passing counts.

After all suites passed, a non-atomic cleanup request was read while incomplete by the task-owned controller. Its `finally` block safely stopped the isolated cluster. Cleanup then verified the owned listener/process and stopped it, rotated only the disposable cluster's test-role password offline without saving it, briefly restarted that same cluster to revoke remaining synthetic sessions through the existing audited service, and stopped it again. No test result was altered and no configured database was contacted. The retained request reader now tolerates incomplete JSON and request writers must publish with an atomic rename.

## Migration and production prerequisites

New additive migration: `authentication.0002_authratebucket`, dependent on Phase 5's `authentication.0001_initial`. It preserves existing user/session/audit data. Its upgrade/reversal/reapply test uses a disposable database and confirms existing session access remains valid. Previous doctor/report migrations remain required. No migration was applied to the configured database.

Required release settings/infrastructure:

| Setting / prerequisite | Requirement |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `vedaahar_backend.release_settings`, or a reviewed deployment module inheriting it |
| Authentication runtime | Qualified Django 5.2 LTS patch line, DRF/SimpleJWT/PyJWT baseline above; clean pinned installation and full security gates before rollout |
| `DJANGO_DEBUG` | Exactly `False`; non-debug startup requires the validated release profile |
| `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY` | Explicit, independent, high-entropy secrets; at least 50 characters required by this profile |
| `AUTH_RATE_LIMIT_KEY` | Separate high-entropy secret, at least 32 characters; stable across workers/restarts |
| `DJANGO_ALLOWED_HOSTS` | Explicit intended hosts, no wildcard; production must replace test domains |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_HOST`, `POSTGRES_PASSWORD` | Explicit approved database/role; least privileges and reviewed network/TLS policy, particularly for a remote database |
| Private storage roots | Absolute `MEDICAL_DOCUMENT_PRIVATE_ROOT` and `DOCTOR_CREDENTIAL_PRIVATE_ROOT`, outside public media, with restricted filesystem permissions |
| `AUTH_TRUSTED_PROXY_CIDRS` | Exact trusted ingress peers; no universal CIDR; bind/firewall the backend so clients cannot impersonate the edge |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Explicit HTTPS origins if required for the approved browser/admin topology |
| HSTS settings | Keep seconds zero until independently verified HTTPS; no automatic subdomain/preload enrollment |
| Android release URL | Explicit real HTTPS origin via `agenticReleaseApiBaseUrl`/approved local property; production signing supplied separately |
| Operations | Shared PostgreSQL counter capacity/retention, privacy-safe logs at every layer, abuse alerts, recovery/support, certificate renewal, secret rotation, worker health checks |

Review backups and `migrate --plan`, rehearse in a disposable environment, apply the additive schema before new traffic, then coordinate all API workers and client upgrades. Old workers and old registration contracts must not remain an accidental fallback. Do not reuse this task's test certificate, signing identity, sample domain or generated secrets. A real production WSGI/ASGI server/proxy must be qualified; using Django `runserver` behind the controlled local TLS bridge was only a test arrangement.

The application server must preserve the actual socket peer until this middleware validates it. Disable independent forwarded-header preprocessing (for example, Uvicorn's proxy-header processing), or separately qualify matching trusted peers and scheme handling; never use a universal forwarded-header trust setting. Otherwise an application server can erase the trust boundary before Django sees the request.

The supported overlay closes authentication-package drift, but it does not reconcile every existing Python/optional-agent constraint. Outstanding dependency findings already noted in `security-constraints.txt`, optional services and a reproducible full deployment lock remain rollout work. No production vulnerability scan or penetration-test certification is claimed.

## Files, reproduction and cleanup

The task-specific [source manifest](../build/phase6-release-20261107/phase6-source-manifest.json) and [patch](../build/phase6-release-20261107/phase6-changes.patch) compare against the **480-file pre-task snapshot** and enumerate **45 modified/new files**; unrelated dirty work and historical reports are preserved. Backend changes cover authentication models/throttle/proxy/logging/startup/profile/registration, doctor identity endpoints, auth migration and cleanup command, focused tests and dependency declarations. Android changes cover the existing client/policy, release/debug manifests, network resource, release guards, neutral signup handling, doctor error messages and release/security tests. Updated older fixtures preserve their purpose under the intentional 202 contract. The proxy template is new; no proxy was deployed.

Reproduction uses a **fresh** `build/phase6-release-<stamp>` directory, the retained owned PostgreSQL runtime/settings/JSON runner, the isolated dependency overlay, test-only certificate generator, explicit suite request and guarded device runner. The runtime refuses an existing PG data directory and bypasses the configured `.env`. Certificate fixtures and ephemeral APK signing keys are generated locally; no host trust-store change is needed. Re-run the real TLS suite only against a verified owned listener/database, not an unrelated localhost service.

Core Android commands used:

```powershell
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' :app:testDebugUnitTest
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' '-PagenticReleaseApiBaseUrl=https://release.vedamrit.test/' --init-script build/phase6-release-20261107/release-tests.init.gradle :app:testReleaseUnitTest --tests com.example.vedaahar.network.ReleaseTransportSecurityTest --tests com.example.vedaahar.network.ReleaseAuthenticationIntegrationTest --tests com.example.vedaahar.care.CandidateHospitalPhotosTest
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' '-PsecurityTestBuildType=release' '-PagenticReleaseApiBaseUrl=https://release.vedamrit.test/' --init-script build/phase6-release-20261107/release-device.init.gradle :app:assembleRelease :app:assembleReleaseAndroidTest
```

The normal debug suite and scoped release suite intentionally use different configurations; debug draft-presentation fixtures are not represented as release tests. Ephemeral signing/re-signing happens only to task-owned copies after build. The signed artifact's non-debug properties were confirmed both statically and on the phone.

[Device cleanup](../build/phase6-release-20261107/device-cleanup.json) confirms that the fresh test packages and owned ADB reverse mappings were removed, the original power setting restored, the normal app left untouched and system trust unchanged. [Final cleanup](../build/phase6-release-20261107/cleanup.json) records stopped task-owned HTTP/PostgreSQL/TLS services, audited synthetic-session revocation, and removal of generated private signing/TLS keys and synthetic credential files. The stopped disposable cluster, signed test artifacts and non-secret evidence remain local; do not publish the evidence directory as a release artifact. [Final evidence verification](../build/phase6-release-20261107/final-summary.json) checks counts, source hashes, artifact/PDF evidence and cleanup. No configured database or production service was modified.

## Remaining risks and next task

Public release still requires clean dependency/CI qualification, real-domain TLS/proxy/firewall/log validation, production signing, operational recovery/monitoring and a broader device matrix. Generic responses do not eliminate the chained signup/login inference described above. Offline revocation, lost-key confirmation and already-exported document limitations from Phase 5 remain. Rooted-process compromise, screenshots, clinical-cache encryption and public-export recall are separate controls. No unrestricted self-service reset/email verification, CAPTCHA, device attestation, seamless JWT key ring or full penetration test is supplied here.

**Recommended Phase 7 task:** establish a reproducible production dependency/build/security gate, then qualify trusted enrollment/recovery before unrestricted public signup. Review this Phase 6 evidence and the remaining limits first. **No Phase 7 implementation or deployment has begun.**
