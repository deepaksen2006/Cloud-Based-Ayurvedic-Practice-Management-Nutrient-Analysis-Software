# VedAmrit Phase 7 — Reproducible production build and security gates

Validation: **8–11 November 2026, Asia/Calcutta**. **Release gate BLOCKED; Phase 7 is not complete.** ChromaDB has unresolved advisories. No deployment, publication, production signing, configured-database modification, or Phase 8 work was performed. Only synthetic accounts/documents were used.

## Final continuation — 11 November 2026

**PHASE 7 STATUS: INCOMPLETE. Local assessment remains 14 passed, 1 failed, 5 incomplete.** New evidence is in [`build/phase7-production-final`](../build/phase7-production-final/). The previous report is preserved there as `report-before.md`; earlier successful artifacts/logs remain intact. No full historical 761 Django or 401 Android suite was rerun. No Gradle, emulator or device operation was started. Hash comparison confirmed **523 previously scanned application files unchanged**.

### Newly verified passes

| Scope | Actual result | Qualification limit |
|---|---|---|
| Release-harness/policy regression | **35 passed, 0 failed/errors/skipped** (12 policy + 23 focused review tests) | No application database, Gradle, models or device used |
| Provisioning controls | **7 distinct checks passed** | Corrupt/correct/repeated wheel hashes; pip/uv trusted and untrusted TLS; not full fresh provisioning |
| Existing release APK | **Inspection, direct test signing and v2/v3 signature verification passed** | Full Gradle artifact gate remains incomplete |
| Final source/APK secret scans | **Zero findings** | Source scan includes 121 external files; time-bound evidence |
| Runtime/JDK identity | Patched CPython 3.13.18/3.14.10/3.11.18, 64-bit builds; JDK 17.0.21.0.2; archive SHA matches pin | Existing owned installations reverified, not fresh provisioning |

Provisioning control tests used a disposable loopback HTTPS index. Untrusted certificates caused nonzero client exits and **zero HTTP requests**; process-scoped trusted CA controls succeeded. A bad wheel hash failed; two correct-hash downloads matched. Nothing was installed, no host trust store was changed, the server stopped and private keys were removed. Git OpenSSL 3.5.5 created test certificates only; Python TLS used OpenSSL 3.5.9. The first control harness lacked a certificate-generation library and was changed to use the available standard CLI without installing dependencies. Its native Windows certificate-error predicate then required correction; **only that single TLS case was rerun and passed**. Initial logs/results are retained, not discarded. See `provision-control-results.json`, `pip-tls-qualified/` and `provision-controls-summary.json`.

Fresh Python/tooling bootstrap remains **INCOMPLETE**: earlier vendor download/read timeouts prevented a complete success manifest. It was not retried for another 20-minute download cycle on this constrained host. Successful control tests and reverified existing runtimes are not substitutes for fresh-install/repeatability evidence. JDK verification reused the checksum-verified owned ZIP; no new/global JDK installation occurred.

### Review and repairs to the qualification scripts

- `common.py` now rejects optimized Python (`-O`/`-OO`) before actions, preventing validation assertions and assertion-wrapped commands from being bypassed.
- `android.py` checks free physical RAM and available commit **before every Gradle call**, refuses below the documented 8 GiB headroom, uses a bounded clean-environment exact-patch/provider JDK probe, rejects empty/skipped/failed default JUnit evidence, and supports `--build-only`. That mode reproduces the two clean APK builds without repeating historical tests and never emits a unit-test pass. Watcher disabling, single worker and strict dependency verification remain.
- `artifact.py` validates exact compiled attribute names/namespaces, every cleartext rule and system-only certificate anchors; rejects unreviewed domain/debug overrides; binds full-mode input to its workspace APK; records package/version; compares the signing certificate fingerprint to the generated test identity; and verifies signed/inspected payload equality. It also requires the pinned JDK and an owned workspace. `--existing-apk` still writes a separate inspection record and cannot pass the full artifact gate.
- `provision.py` now records safe failure metadata on timeout/nonzero exit, requires unused output directories, checks tooling dependencies and records lock hashes. TLS validation, hash requirements, serial downloads, bounded timeouts and `--no-bin --no-registry` remain enabled.
- `ci.py` includes the new focused tests in the mandatory self-test step. No patient/doctor application behavior, dependency input, lockfile or schema was changed in this continuation.

The stricter compiled-attribute parser initially missed AAPT’s full Android namespace; that harness issue was fixed, covered by a focused test, and the real APK inspection then passed. It was not treated as an application defect. `review-file-changes.json` records the six reviewed/modified source files.

Current APK: `com.vedamrit`, version **1.0** / code **1**. Test certificate SHA-256: `31308f51da20a235bb160e7ea4169dbcd27f1b387dfe8109d2319d0cb7e49f7b`. New disposable-signed APK SHA-256: `3a2eef51deadf912cccb84748dc2a9a629191278b94e1b8786fb20062082f1dd`. The unsigned APK hash remains the preserved value below; signed payload equality passed. Disposable signing keys/certificates vary, so signed test hashes are not an unsigned-build reproducibility claim.

### Confirmed blockers and incomplete checks

- **FAILED:** ChromaDB 1.5.9 is still a real production dependency, through `backend/requirements.txt → langchain-chroma 1.1.0 → chromadb>=1.3.5,<2.0.0`. Installed metadata confirms that path. PyPI still lists 1.5.9 as latest and the four advisory records list no fixed version. Before/after remains 1.5.9; no lock was changed, no advisory was suppressed, and no unnecessary RAG regression was run without a dependency change. See `production-chroma-dependency.json` and `chromadb-advisories.json`.
- **INCOMPLETE (five):** fresh provisioning; patched-JDK repeatable Android build; final-toolchain Android test qualification; Android release TLS/backend integration; complete Gradle artifact qualification. Existing APK inspection/direct signing and pip/uv TLS controls do not close these gates.
- Current preflight recorded approximately **3.40 GiB free RAM**, below the **8 GiB free-RAM** qualification policy, despite adequate commit headroom. The actual guard recorded the refusal in `current-host-memory.json`; **no Gradle process was launched**. Recommend 32 GiB installed RAM and stable 8 GiB free RAM/commit; this is practical headroom, not a proven minimum. Preserve the earlier merge timeout/native file-watcher access-violation logs; memory causation of that crash is unproven.

The final modified-source scan reports exit 0 / zero findings, with a matching provenance fingerprint. Its outer 45-second launcher timed out before writing a completion sentinel; individual scanner/provenance results completed and are retained. **No successful aggregate pipeline/launcher run is claimed.** See `source-review.json`.

**DATABASE SAFETY:** the configured/shared database was not accessed or modified in this continuation. **DEPLOYMENT:** nothing was deployed, published or installed on a device. **PHASE 8:** not started; no release exceptions accepted.

The Phase 1–6 reports and roadmap were reviewed. This report distinguishes current successful component runs from diagnostic failures and incomplete qualification. No successful full CI/release-gate execution is claimed.

## Build architecture and threat model

Android communicates with Django REST and PostgreSQL. The embedded LangGraph/LangChain/Chroma agent shares the backend environment; voice HTTP, native voice inference and OCR use separate environments. Existing revocable sessions, Keystore credentials, doctor verification/review authorization and PDF freshness/ownership controls are preserved.

The pipeline addresses dependency drift/tampering, vulnerable packages, leaked secrets, release/debug configuration drift, invalid TLS, unauthorized medical-document access and accidental use of the configured database. It does not establish clinical accuracy, model licensing, complete OS/native-binary vulnerability coverage, production operational readiness or a penetration-test certification.

## Supported toolchains and reproducible installation

Required release target: **Windows x64**, backend/voice HTTP **CPython 3.13.18**, voice inference **3.14.10**, OCR **3.11.18**, Microsoft JDK **17.0.21.0.2+1**, Gradle **8.13**, AGP **8.13.2**, Kotlin **2.3.0**, Android compile/target **36**, minimum **24**, PostgreSQL **18** (observed **18.6**), uv **0.13.7**. See [toolchains](../release/toolchains.json).

Older locally installed Python/JDK versions are not accepted as the patched release baseline. Owned Python runtimes use the python-build-standalone 20261026 builds (OpenSSL 3.5.9); their provenance is retained locally. The JDK ZIP was checked against Microsoft's published SHA-256 `49154292866386b2f4f09a3ecf3be07ab80a419149c84ec1d4419b9eec9e4b64`, inspected and extracted only under the owned output. No global JDK/PATH installation was changed. [Python security release](https://www.python.org/downloads/release/python-31318/), [Microsoft security update](https://devblogs.microsoft.com/java/java-openjdk-october-2026-patch-security-update/).

`requirements/*.in` declares reviewed inputs; Windows/Python-specific lockfiles contain the resolved transitive graph and wheel SHA-256 hashes. Installation requires the exact interpreter/platform, binary wheels and all hashes, refuses an existing environment, runs dependency conflict checks and records the package inventory. Critical upgrades are explicit: Django 5.2.19 and pypdf 6.21.4, among the reviewed locked versions. Agent-engine requirements delegate to the unified backend graph. [Secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/).

Fresh patched application environments passed installation and dependency checks: backend **140**, voice HTTP **17**, inference **46**, OCR **36** distributions. Tooling has a separate **29-distribution** lock. Gitleaks **8.30.1** has pinned archive/executable hashes. Four cached voice/model snapshots and the copied RAG index have explicit provenance/checksums; no weights are published.

The first fresh interpreter provisioner attempt failed with download/read timeouts for two archives; it was not counted as a pass. The provisioner now downloads minors sequentially with a 180-second read timeout and bounded process timeouts, retaining certificate validation. Final fresh provisioner result: **INCOMPLETE: no successful final provisioned.json**. [uv timeout controls](https://docs.astral.sh/uv/reference/environment/).

Isolation correction: the initial uv download registered three owned interpreter discovery entries. Exact path checks and a saved snapshot preceded removal of only those entries; reinspection found none remaining. The final provisioner uses `--no-bin --no-registry`. Original environments and other registrations were preserved. See `runtime-isolation.json` in the evidence directory.

## Android release controls and validation

Release uses HTTPS-only remote networking, system certificate trust and default hostname validation, with no trust-all manager or redirect bypass. Existing Keystore/AES-GCM storage remains; the unused deprecated AndroidX Security Crypto dependency was removed. Release-only manifest/XML disables backup and excludes credential/clinical domains from cloud/device transfer. Debug behavior is preserved.

Strict dependency locks and SHA-256 verification cover Gradle artifacts. The existing wrapper JAR differed from the official 8.13 checksum; JAR/scripts were replaced together with verified official files. Distribution SHA-256 is `20f1b1176237254a6fc204d8434196fa11a4cfb387567519c61556e8710aed78`; wrapper JAR is `81a82aaea5abcc8ff68b3dfcb58b3c3c429378efd98e7433460610fecd7ae45f`. Three missing parent-metadata hashes were added only after HTTPS publisher/cache byte checks; no artifact hash mismatch was waived. [Gradle verification](https://docs.gradle.org/current/userguide/securing_dependencies.html).

Signing uses four external environment variables, all-or-none. `productionRelease=true` requires a complete signer and a real remote HTTPS origin; reserved test domains fail. Qualification uses `https://release.vedamrit.test/`, an unsigned APK and a generated disposable signer. No production key, real endpoint or APK installation/distribution is required. The artifact gate checks compiled resources/DEX/permissions/backup policy, embedded secrets/debug origins and APK signature verification; test private keys are removed afterwards.

Final patched-JDK Android qualification is **INCOMPLETE**. The preserved run exited 1: native-library merge timeout followed by an access violation in the Windows file-watcher thread (`gradle-fileevents.dll` / `ntdll.dll`, `hs_err_pid61636.log`). Earlier attempts also recorded native memory-allocation failures. The latest crash is not proven to be caused by memory exhaustion. `--no-watch-fs` is now applied by the qualification runner; this mitigation has not been build-validated. [Gradle file-watching control](https://docs.gradle.org/current/userguide/file_system_watching.html).

The original APK and all **51 JUnit XML files / 401 passed, 0 failures/errors/skips** were inspected and preserved. Two earlier strict clean builds produced byte-identical APKs under JDK 17.0.20.1. No historical 761/401 suite or full Android build was rerun; new targeted harness checks are listed above. Current TLS integration remains **INCOMPLETE**: the copied workspace outputs were cleaned by the failed build, so the release JVM target would trigger application compilation; no new Gradle operation was attempted on the constrained host. Historical Phase 6 TLS results are not promoted to Phase 7.

**Narrower artifact checks now PASS** on the preserved APK: non-debuggable manifest, cleartext disabled, system CA only, backup disabled, known debug origins absent, Keystore code present, no APK-string secret findings, bounded legacy storage permissions and direct disposable-key signing. Official SDK `apksigner.jar` verified APK signature schemes v2/v3. This uses a 128 MiB signing JVM and no Gradle. The complete artifact gate remains **INCOMPLETE**: generated BuildConfig checks, production signing/origin rejection and external Gradle signing are explicitly unverified (`null`/`false` in `release-artifact-inspection.json`).

The first inspection caught an omitted normal permission in the harness allowlist: `ACCESS_WIFI_STATE` is merged by pinned MapLibre 13.7.1. Its provenance was reviewed before allowing it; both external-storage permissions remain capped at API 28. The first direct-signing attempt hit the SDK batch launcher syntax; calling the official signer JAR directly resolved it. These attempts and logs remain preserved. The successful test key and extracted string file were removed.

Preserved unsigned APK SHA-256: `a6f39f5a7c60c8d4598e0c84bf1e104126cce46196d5c5ad9548b21870b7bf3a`. Disposable-test-signed APK SHA-256: `3a2eef51deadf912cccb84748dc2a9a629191278b94e1b8786fb20062082f1dd`. Current proof: `build/phase7-production-final/artifact/release-artifact-inspection.json` and `test-signature-verification.log`; earlier signed artifacts remain preserved. No production signing, installation or distribution occurred. Earlier empty-cache/strict-build success is retained; final patched-JDK reproducibility is not inferred from it.

**No Phase 7 physical-device run was performed.** Historical Phase 6 phone evidence is not a new result. Release-mode JVM/network tests are not installation or physical Keystore verification.

## Django production readiness

`release_settings` fails closed on DEBUG, hosts/CSRF origins, independent Django/JWT/rate keys and trusted proxy networks. Authentication throttling uses shared PostgreSQL storage. Private credential/report roots remain outside public media. Remote PostgreSQL requires `verify-full` and an absolute existing CA file; only disposable loopback databases use plaintext. HSTS stays disabled until the actual intended HTTPS domain is verified.

`DJANGO_STATIC_ROOT` must be absolute and disjoint from public/private medical roots. Manifest static storage and an Nginx static-only alias support collection separately from startup. Waitress binds loopback, bounds connections/body size, preserves the actual proxy peer for validation, suppresses tracebacks and supports shutdown. Minimal no-store liveness/readiness endpoints test shared schema/storage without returning patient data or internal exceptions. Deployment checks, collectstatic, route compatibility and actual worker lifecycle passed on the disposable environment. HSTS-not-enabled warnings are intentional, not hidden.

Production prerequisites include real domain/proxy/firewall qualification, restricted document permissions, secret provisioning/rotation, production signing, database certificate validation, monitoring and recovery/drain rehearsal. Local controlled tests do not certify these deployment-specific controls.

## CI/CD quality gates

[Workflow](../.github/workflows/release-validation.yml) uses immutable action commits, read-only permissions and a Windows runner. External repositories require immutable reviewed commits. Missing binaries, assets, repository access or unsupported toolchains fail/incomplete the affected gates. No deploy/publish/upload or production signing secrets are present. Hosted CI has **not** been executed; required-check/branch-protection setup remains an operator task.

The 20 mandatory gate names cover toolchains/installations, Android build/tests/TLS/artifact, Django/agent/migrations/production/lifecycle/API contracts, voice/OCR, Python/Maven vulnerabilities, secrets and gate self-tests. Missing/skipped/empty/stale/tampered/source-drift evidence prevents success. Twelve gate-policy tests passed; unsupported JDK/Python negative preflight evidence is retained separately. Component qualification below was run sequentially, rather than represented as one successful full pipeline.

## Security scans

Python scanner exit codes (zero means no reported findings): `{"backend": 1, "ocr": 0, "tools": 0, "voice-http": 0, "voice-inference": 0}`. pypdf 6.21.2's seven advisories disappeared after the explicit 6.21.4 patch and clean reinstall. **ChromaDB 1.5.9 remains blocked: five rows / four distinct advisory IDs** (PYSEC-2026-311 duplicated, plus PYSEC-2026-3814/3815/3813), including critical server-side code injection; no fixed version was returned by the scan. Embedded use narrows exposure but is not a vulnerability waiver. [Maintainer issue](https://github.com/chroma-core/chroma/issues/7909), [advisory](https://osv.dev/vulnerability/PYSEC-2026-311).

Preserved Maven OSV scan: **132 components, zero findings**; the locked graph is unchanged. The final modified-source scan reports **exit 0, zero findings**, including 121 copied external files. Current source fingerprint: `d6facd1c5505000af69128385778e8502537987c1a0785655b075243b389325d`; matching provenance and individual scan proof are under `build/phase7-production-final/`. Scanning excludes configured `.env`, private exports and real signing files. Only the exact unsigned synthetic JWT fixture line remains allow-marked; no broad directory exception was added.

Scans are time-bound findings, not a guarantee that dependencies are vulnerability-free. ChromaDB remains a mandatory red gate; no ignore or severity downgrade was introduced.


### Precisely scoped ChromaDB blocker

On 11 November, PyPI still reports **1.5.9** as latest and all four OSV records contain no fixed-version event. `build/phase7-final-evidence-20261111/chromadb-blocker.json` preserves the current responses.

| Advisory | CVE | Concern |
|---|---|---|
| [PYSEC-2026-311](https://osv.dev/vulnerability/PYSEC-2026-311) | CVE-2026-45829 | Pre-authentication model code execution on the Chroma HTTP API; CVSS 9.3 |
| [PYSEC-2026-3814](https://osv.dev/vulnerability/PYSEC-2026-3814) | CVE-2026-45833 | Model code execution through collection updates |
| [PYSEC-2026-3815](https://osv.dev/vulnerability/PYSEC-2026-3815) | CVE-2026-45831 | RBAC scope checks fail across tenant/database/collection boundaries |
| [PYSEC-2026-3813](https://osv.dev/vulnerability/PYSEC-2026-3813) | CVE-2026-45830 | Cross-tenant collection authorization bypass |

`backend/agent_engine/rag/retriever.py` constructs embedded `langchain_chroma.Chroma` with a local persistence directory. The release scripts do not start the Chroma HTTP server implicated by these advisories. This is an exposure assessment, not proof that the package is safe or an approved exception. Keep Chroma endpoints unexposed, model/index inputs trusted and storage/service privileges restricted while remediation is reviewed. The vulnerability policy still fails on these findings. A patched, reviewed dependency/backport or qualified replacement must preserve RAG behavior and be rescanned; any exception needs an explicit recorded approval, scope, compensating controls, expiry and gate-policy review. **No exception is accepted here.** [PyPI metadata](https://pypi.org/pypi/chromadb/json), [OSV](https://osv.dev/vulnerability/PYSEC-2026-311).

## Disposable PostgreSQL migration and regression evidence

All writes used freshly initialized owned PostgreSQL clusters on random loopback ports, random credentials and `phase7_*` databases. No configured `.env`/database was used. Final backend evidence records the cluster stopped. **No Phase 7 schema migration was added.** All **38** migrations applied, reversed and reapplied on the disposable empty database; migration drift/history checks and representative populated review/PDF/doctor/session upgrade tests passed. This does not qualify reversal of real clinical data.

| Suite/check | Verified result |
|---|---|
| Django, patched Python / PostgreSQL | **761 passed; 0 failed, errors or skipped** |
| Agent pytest | **57 passed + 20 subtests**; overlaps selected Django agent cases, not an additive unique total |
| Voice HTTP/adapters | **79 passed; 0 failed, errors or skipped** |
| Native voice startup/warmup | **4 passed; 0 failed/errors/skipped**: whisper_en, mms_hi, system_speech_en, indicconformer_hi |
| OCR | **39 passed; 0 failed/errors/skipped**, including real synthetic PNG/JPEG/scanned-PDF extraction |
| Release-harness/policy tests | **35 passed, 0 failures/errors/skips**; includes 12 policy and 23 focused tests |
| Preserved Android debug tests | **401 passed; 0 failures/errors/skips**, JDK 17.0.20.1; final-JDK qualification incomplete |
| Phase 7 release TLS/real-backend tests | **INCOMPLETE**, no current qualified run |
| Preserved APK inspection/direct test signing | **Passed**, zero APK secret findings; full Gradle artifact gate incomplete |
| Final source scan / syntax | **0 findings**; 24 Python, 2 YAML, 4 XML files parsed |
| Migration plan/apply/drift/history/roundtrip | **All passed**, 38 migrations |
| Deploy check / collectstatic / API contract / worker lifecycle | **All exit 0** |
| Physical device / hosted CI / public deployment | **Not performed** |

Backend coverage includes session replay/revocation/password/suspension, role/patient isolation, doctor identity/review freshness/revisions/concurrency, AI/RAG generation and draft/approved PDF access. Voice warmups use synthetic tone/TTS and cached models; they are not speech/clinical accuracy qualification. OCR has actual engine execution as well as API/unit coverage.

Diagnostic runs are retained, not added to final pass counts: initial Django 753 tests had 9 failures/10 errors; a later 759 had 5 OCR failures. Root causes were isolated-test database-name guards, an implicit mocked voice port, debug health assumptions and OCR startup/worker configuration. Guards were preserved and harness inputs corrected; the final 761-test run passed. One native-worker inventory attempt failed; the second clean environment passed. Older-JDK integration/artifact attempts correctly failed after the patched-JDK guard was added. MemoryError/native allocation failures and interpreter download timeouts are environmental. The latest patched-JDK crash is a separate confirmed native file-watcher access violation after a merge timeout; the log does not prove memory caused it. None is counted as an application pass.

## Mandatory-gate status at handoff

This is a local assessment of preserved component evidence, not a successful automated full-CI decision: **14 passed, 1 failed, 5 incomplete**. No release exceptions have been accepted.

| Mandatory gate | Status | Evidence/limit |
|---|---|---|
| `toolchains` | **PASSED** | Pinned Python/JDK identities and JDK rejection-policy evidence; build qualification is separate. |
| `python-installation` | **INCOMPLETE** | Application graphs preserved; 7 checksum/TLS control checks pass; full fresh bootstrap/tooling repeatability remains incomplete. |
| `android-build` | **INCOMPLETE** | Earlier repeatable APK preserved; patched-JDK native merge timeout/file-watcher crash. |
| `android-tests` | **INCOMPLETE** | 401/401 preserved under earlier JDK; no final-JDK run. |
| `release-tls` | **INCOMPLETE** | No completed current release-client/TLS/backend run. |
| `release-artifact` | **INCOMPLETE** | Existing APK inspection/direct signing passed; full Gradle signing/configuration checks unverified. |
| `django-tests` | **PASSED** | 761/761, zero failures/errors/skips. |
| `agent-tests` | **PASSED** | 57 plus 20 subtests; overlap with Django noted. |
| `migrations` | **PASSED** | 38 apply/reverse/reapply; drift/history and upgrade tests. |
| `production-profile` | **PASSED** | Deploy check/collectstatic and release-security tests. |
| `worker-lifecycle` | **PASSED** | Actual Waitress start/readiness/shutdown, exit 0. |
| `api-contract` | **PASSED** | Retrofit routes/methods resolve against Django, exit 0; full E2E separate. |
| `voice-http` | **PASSED** | 79/79. |
| `voice-inference` | **PASSED** | 4/4 native profile warmups; no accuracy claim. |
| `ocr` | **PASSED** | 39/39, including synthetic engine execution. |
| `live-ocr` | **PASSED** | Actual Django-to-OCR cases in the 761-test run, no skips. |
| `python-vulnerabilities` | **FAILED** | Four distinct ChromaDB advisories; no accepted exception. |
| `android-vulnerabilities` | **PASSED** | 132 Maven components, zero reported OSV findings in preserved scan. |
| `secrets` | **PASSED** | Final modified-source scan plus 121 external files, and APK scan: zero findings; matching provenance fingerprint. |
| `gate-self-tests` | **PASSED** | 35 focused release-harness/policy tests passed, zero failures/errors/skips. |

The complete release gate remains **false**. Physical-device and hosted-CI execution are additionally unverified; no historical result substitutes for a missing current qualification.

## Evidence, commands and artifact retention

Primary local evidence (ignored build outputs, not committed binaries):

- `build/phase7-production-final/`: current 35-test/7-control results, dependency path/advisories, runtime/JDK/memory proof, hardened APK/certificate/signature metadata, copied APKs, fresh source scan/provenance, preserved historical JSON/XML, review changes and final evidence manifest.

- `build/phase7-production-20261108/`: starting snapshot, install inventories, external source manifests, voice/OCR/model results, runtime/JDK provenance and controller logs.
- `build/phase7-backend-release-20261109/`: `django-tests.json`, `backend-gates.json`, `agent-tests.xml`, migration/lifecycle/API proof and stopped owned-cluster record.
- `build/phase7-android-release-20261109/`: patched-JDK identity, clean/rebuild logs, JUnit evidence and unsigned APK, when qualified.
- `build/phase7-integration-final-20261109/` and `build/phase7-artifact-final-20261109/`: controlled TLS and artifact evidence, when completed.
- `build/phase7-final-evidence-20261111/`: preserved policy/earlier scan evidence and refreshed Chroma advisory records.
- `build/phase7-source-qualified-20261111/`: final source fingerprint, zero-finding scan, syntax checks and corrected provenance.
- `build/phase7-apk-qualified-20261111/`: successful compiled-APK inspection, direct test signing/signature verification and checksums.
- `build/phase7-provision-final-20261111/`: fresh sequential provisioner logs and final manifest, when completed.

Choose unused output paths. From the repository root:

```powershell
# Use an independently provisioned patched CPython and the reviewed JDK.
$env:JAVA_HOME = $phase7ReviewedJdk
& $phase7PatchedPython -B -m scripts.release.provision --out build/phase7-provision-example
$runtime = Get-Content build/phase7-provision-example/provisioned.json -Raw | ConvertFrom-Json
& $runtime.tools_python -B -m scripts.release.ci `
  --out build/phase7-ci-example --pg-bin 'C:/Program Files/PostgreSQL/18/bin' `
  --voice-source 'D:/vedamrit-voice-assistant' --ocr-source 'D:/vedamrit-ocr/vedocr' `
  --ocr-python $runtime.ocr_python --worker-python $runtime.worker_python `
  --tesseract 'C:/Program Files/Tesseract-OCR/tesseract.exe' `
  --rag-index 'D:/VedAmrit/backend/agent_engine/rag/vectorstore'
```

Required native inputs include Android SDK 36/build-tools 35.0.0, Tesseract 5.5.3.20260724 (Leptonica 1.87.0 and English data), Windows speech support and reviewed cached model/index assets. External observed revisions: voice `22f3e359b316cb2bcf0d796e356408cfb6e6c22e`; OCR `33c696c79590d0d2609986fc279d69683496e44c`. Copied-file manifests additionally bind dirty source bytes. Neither external repository's configured environment or medical storage is copied.

Lockfile SHA-256 identities for this report:

| File | SHA-256 |
|---|---|
| `requirements/backend-win-py313.lock` | `0e3ec9c9a2d74be35f2d0c75127d28eba351a238375dd24e6fa8df1c35e429b6` |
| `requirements/bootstrap-uv.lock` | `82d9f2d29ed5065f8ef5ef4e5916e67c8758009fae93a3ebeddf380094a79213` |
| `requirements/ocr-win-py311.lock` | `735d7e91ad66d61c633e18d35964d1dfa94013d9188de2c8f56b3776fa034082` |
| `requirements/tools-win-py313.lock` | `3344681e38a7572179553d765668caf4be3e5bfc5a6ad42090db5f778765a342` |
| `requirements/voice-http-win-py313.lock` | `20eb1a3532a4e285fea745ca3c8894d92cee1cecc8998e63d25a10043b5f8d69` |
| `requirements/voice-inference-win-py314.lock` | `8a47188082c713281b1e77c36ea9a543a86f6085801485e66069da00461a0d71` |

### Remaining qualification on a higher-memory machine

Earlier snapshots recorded about **3.29 GiB free of 13.70 GiB physical RAM**, later falling to **1.28 GiB**; this continuation independently recorded about **3.40 GiB**. No further Gradle operation was started. Recommend a Windows x64 host with **32 GiB RAM**, at least **8 GiB free physical RAM and 8 GiB available commit** throughout qualification, one worker and the existing 1536 MiB Gradle heap. This is operational headroom, not a measured minimum. Also investigate the native file-watcher crash; disabling watching is a mitigation awaiting build verification. See `final-memory-decision.json`, `android-clean.log` and `hs_err_pid61636.log`.

Use the exact toolchains/SDK above and the reviewed source/lockfiles. On a new machine, provision the same runtimes, binaries and model/index assets first. Execute these remaining targets **sequentially**, with unused output names; do not repeat Django/voice/OCR suites to close an Android-only gap. The `--build-only` runner below requalifies Android compilation/inventory and two clean APK hashes, without rerunning the 401 tests. It leaves the final-toolchain test gate incomplete. These commands were **not executed after the latest instruction**.

```powershell
Set-Location 'D:/VedAmrit'
function Assert-Phase7Memory {
  $phase7Memory = Get-CimInstance Win32_OperatingSystem
  $phase7Perf = Get-CimInstance Win32_PerfRawData_PerfOS_Memory
  $phase7CommitFree = [int64]$phase7Perf.CommitLimit - [int64]$phase7Perf.CommittedBytes
  if ($phase7Memory.FreePhysicalMemory -lt (8 * 1024 * 1024) -or
      $phase7CommitFree -lt 8GB) {
    throw 'Need stable free RAM and commit headroom before Gradle.'
  }
}
Assert-Phase7Memory
$env:JAVA_HOME = 'D:/VedAmrit/build/phase7-production-20261108/patched-jdk/jdk-17.0.21.0.2+1'
$phase7Python = 'D:/VedAmrit/build/phase7-production-20261108/backend-release/Scripts/python.exe'

& $phase7Python -B -m scripts.release.android --build-only --out build/phase7-android-reproduce-b
if ($LASTEXITCODE) { throw 'Android qualification failed; stop here.' }

Assert-Phase7Memory
& $phase7Python -B -m scripts.release.integration `
  --out build/phase7-tls-reproduce-b `
  --pg-bin 'C:/Program Files/PostgreSQL/18/bin' `
  --workspace build/phase7-android-reproduce-b/android-workspace `
  --rag-index backend/agent_engine/rag/vectorstore
if ($LASTEXITCODE) { throw 'Release TLS qualification failed; stop here.' }

Assert-Phase7Memory
& $phase7Python -B -m scripts.release.artifact `
  --out build/phase7-artifact-reproduce-b `
  --apk build/phase7-android-reproduce-b/release-validation-unsigned.apk `
  --workspace build/phase7-android-reproduce-b/android-workspace
if ($LASTEXITCODE) { throw 'Complete artifact qualification failed.' }
```

All Gradle calls now include `--no-daemon --no-watch-fs --max-workers=1 --no-build-cache --no-configuration-cache --dependency-verification=strict`, serial GC/in-process Kotlin and `-PagenticReleaseApiBaseUrl=https://release.vedamrit.test/`. Integration initializes a new random-port PostgreSQL cluster, uses synthetic fixtures, and stops/removes its sensitive fixtures afterwards; it does not migrate the configured database. Recheck memory before each subsequent Gradle-dependent target.

To repeat only the already successful narrow APK check, without compiling or running tests:

```powershell
& $phase7Python -B -m scripts.release.artifact --existing-apk `
  --out build/phase7-existing-apk-reproduce-a `
  --apk build/phase7-android-final-20261108/release-validation-unsigned.apk `
  --workspace build/phase7-android-final-20261108/android-workspace
```

This intentionally writes `release-artifact-inspection.json`, not the full gate's `release-artifact.json`. It cannot satisfy the complete artifact gate. No production key is needed.

### Exact next commands for the remaining qualification

Run the memory preflight above on a machine with the stated headroom, set `JAVA_HOME` to the pinned JDK, and use fresh output names. The first Android command above is the next **build-only** target; it does not start PostgreSQL or repeat the historical suites. Follow it with the targeted release-TLS and full artifact commands **sequentially**, stopping on failure.

For the separate fresh provisioning gate, on a clean host with reliable HTTPS access to the vendor/package sources:

```powershell
& 'D:/VedAmrit/build/phase7-production-20261108/patched-runtimes/cpython-3.14.10-windows-x86_64-none/python.exe' `
  -B -m scripts.release.provision --out build/phase7-provision-reproduce-b
```

A new machine must independently provision that bootstrap interpreter and the pinned JDK first. Keep TLS and checksum enforcement enabled. A successful new `provisioned.json`, tooling dependency check and an independent fresh repeat are required; the seven control checks alone are insufficient. No configured database is used by provisioning.

## Files modified, migration and rollback

The workspace already had extensive Phase 1–6 changes. `before-manifest.json`/`before/` and `phase7-file-changes-final.json` distinguish Phase 7 from pre-existing dirty files. Review these groups:

- `.python-version`, backend requirements/security constraints, agent requirements, `requirements/`, `release/` toolchains/env/model/scanner policy.
- `app/build.gradle.kts`, Gradle catalog/wrapper scripts/JAR/properties, dependency locks/verification metadata, release-only manifest/backup XML.
- Android release authentication integration port fixture and debug synthetic-JWT scanner annotation.
- Django release settings/health URLs/tests, `backend/deployment/serve.py`, static Nginx example; isolated-test fixes in authentication, voice gateway and live OCR suites.
- `scripts/release/`, release workflow, Dependabot configuration and this report.

Production environment names/placeholders are documented in `release/backend.env.example`: independent Django/JWT/rate secrets; hosts/CSRF/proxy networks; PostgreSQL credentials/verified TLS; absolute static/private roots. Signing requires `VEDAMRIT_SIGNING_STORE`, `VEDAMRIT_SIGNING_STORE_PASSWORD`, `VEDAMRIT_SIGNING_ALIAS`, `VEDAMRIT_SIGNING_KEY_PASSWORD`. Supply values through a reviewed secret store. None are recorded here.

No new application schema is introduced. Existing migrations require a separately approved production procedure, tested backups and restoration rehearsal. Roll back reviewed application/lock/build files coherently and rerun gates; do not restore vulnerable Python/pypdf as a workaround. Keep the wrapper scripts/JAR/checksums paired. Owned outputs may be removed after retaining evidence; no original application environment needs restoration. Test keys and private seed/TLS fixtures are runner-cleaned. Public proxy/database restore/production key rotation were not performed.

## Remaining blockers and next task

1. **Resolve ChromaDB's unpatched advisories** through a reviewed fixed version, qualified replacement/backport or formally approved narrow exception; the automated gate currently remains failed.
2. Complete fresh provisioning, patched-JDK clean repeatability, final Android/JVM TLS tests and the full Gradle signing/configuration checks on a stable host. Retain existing passes. Investigate native merge timeouts/file-watcher crash; validate the new watcher-disabled command. Do not turn narrower inspection passes into complete-gate passes.
3. Provision hosted CI prerequisites, approved external revisions/model assets and native binaries; execute the entire immutable workflow and configure required checks. Local component passes do not establish hosted-CI reproducibility.
4. Before deployment, qualify actual TLS/proxy/signing/storage permissions, recovery/monitoring and a wider device matrix. Immediate signup followed by login still permits the membership inference documented in Phase 6.

**Highest-priority next task:** remediate the ChromaDB blocker and close the five incomplete gates with scoped qualification on a suitable host, preserving the existing passes. Do not repeat the historical suites unnecessarily. After Phase 7 passes and is reviewed, recommended Phase 8 work is trusted enrollment/recovery plus a controlled backup/restore and ingress/device rehearsal. **Phase 8 has not begun.**
