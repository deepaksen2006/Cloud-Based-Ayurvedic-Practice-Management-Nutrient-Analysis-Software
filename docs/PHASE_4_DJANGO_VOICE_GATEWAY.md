# Phase 4 — Django synchronous voice gateway

Implemented and validated on 2026-10-29 in `D:\VedAmrit` only. The integration plan, Phase 2 extraction report, Phase 3 validation report and actual FastAPI routes/schemas were inspected. No Android UI, scoring engine, Python voice-service implementation, protected backup, live patient database or existing environment was modified. No packages/models were installed or downloaded.

## Architecture and the actual protocol gap

The approved planning document describes asynchronous jobs, gateway-owned sessions/CAS, idempotency, signed scoped service grants, mTLS and a shared ephemeral store. The actual Phase 3 service instead exposes synchronous `/api/v1/{capabilities,transcribe,synthesize,interpret-answer}` operations protected by a configured local bearer token. Its transcribe body is **raw WAV**, not multipart; there are no job IDs, callbacks, polling, confirmation receipts or service-side patient sessions.

This phase implements the latest requested **synchronous, same-host gateway**. A signed-job protocol is not necessary for this bounded deployment: Django authenticates the patient, verifies question/assessment context, resolves canonical presentation data and calls a fixed allowlist of operations on literal loopback. The service remains inaccessible to Android and receives neither patient JWTs nor patient identifiers. Its implementation is unchanged. This is not an implementation of the planning document's asynchronous protocol.

New in-progress assessments exist only in Android today; `AssessmentResult` records represent completed synchronized results. Accordingly, Django issues **immutable signed question contexts**, rather than inventing durable assessment rows or claiming an active assessment exists in its database. Each context binds the authenticated owner, client assessment UUID, bank version, native question/component, locale, random context ID and expiry. Optional existing assessment ID/version references are checked with the existing ORM ownership and content-version helpers.

These Django context signatures are not signed inference grants and are never sent to FastAPI. No confirmed answers, scores, progress, audio or transcripts are saved by this gateway. The future client must explicitly confirm a candidate and validate its current context/question before applying it through the existing Kotlin flow.

## Files changed

Existing files modified by additive registration/configuration changes:

* `backend/vedaahar_backend/settings.py`
* `backend/vedaahar_backend/urls.py`
* `backend/.env.example`

Created:

```text
backend/apps/voice_gateway/__init__.py
backend/apps/voice_gateway/apps.py
backend/apps/voice_gateway/errors.py
backend/apps/voice_gateway/contracts.py
backend/apps/voice_gateway/contexts.py
backend/apps/voice_gateway/serializers.py
backend/apps/voice_gateway/audio.py
backend/apps/voice_gateway/client.py
backend/apps/voice_gateway/views.py
backend/apps/voice_gateway/urls.py
backend/apps/voice_gateway/tests.py
backend/apps/voice_gateway/test_phase3_contract.py
backend/apps/voice_gateway/data/manifest.json
scripts/ExportVoiceManifest.kt
scripts/export_voice_manifest.py
scripts/voice_gateway_test_settings.py
docs/PHASE_4_DJANGO_VOICE_GATEWAY.md
```

No models or migrations were added. Existing working-tree edits were retained, including booking/discovery registration already present in settings/URLs. Of 445 main-project source/configuration/documentation files snapshotted before work, only the three existing files above changed; the other 442, including Android/scoring sources and unrelated edits, remain byte-identical. All 97 snapshotted voice-repository source/test/documentation/configuration files retain identical hashes and file inventory. The backup was not accessed.

## Canonical source and generated presentation export

The active `SequentialDoshaTestScreen` imports the three native engines, not the older 15-question `DoshaQuestionBank`. The exporter compiles and executes the **actual existing Kotlin question objects**:

| Native source | Exported presentation |
| --- | --- |
| `app/src/main/java/com/example/vedaahar/prakriti/PrakritiAssessmentEngine.kt` | 21 questions, IDs `"1"`–`"21"`, options `A/B/C` |
| `app/src/main/java/com/example/vedaahar/vikriti/VikritiAssessmentEngine.kt` | 21 questions, IDs `V1`–`V7`, `P1`–`P7`, `K1`–`K7`; native `not_at_all/somewhat/very_often` options |
| `app/src/main/java/com/example/vedaahar/agni/AgniAssessmentEngine.kt` | 11 questions; native option IDs. Question `"8"` has only `mandagni/vishamagni/samagni` |

`scripts/ExportVoiceManifest.kt` contains no questionnaire literals or scoring mappings. It reads the objects and emits IDs, prompts and ordered option labels. The Python wrapper adds source SHA-256 provenance and a bank digest, using cached Kotlin 2.3.0 compiler dependencies and the existing Java 17 runtime. No Gradle dependency resolution or Android source edits were needed.

The packaged JSON is a generated derivative, **not an independently editable question bank**. There are no scores, dosha assignments or option weights in its presentation content. Regenerate from Kotlin, review and run the freshness check after native changes:

```powershell
python -B scripts/export_voice_manifest.py
python -B scripts/export_voice_manifest.py --check
```

Current bank version:

```text
9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b
```

The gateway verifies the packaged digest and, in a source checkout, the current native source hashes. A stale export fails closed. Backend-only deployment may ship the packaged manifest without Android sources, so CI must run the exporter check before packaging. Do not hand-edit the JSON or use the separate voice project's bilingual JSON as authority.

The native wording is English. Hindi ASR and Hindi ordinal interpretation are supported against the same canonical IDs. A context explicitly reports `question_locale:"en"`. Hindi playback of clinical questions/options fails with `translation_unavailable` until reviewed translations exist; it does not silently synthesize English with MMS or invent Hindi clinical wording. Three fixed non-question instructions are available in Hindi and English.

## Authentication, authorization and retention

* Every defined voice route explicitly uses existing SimpleJWT `JWTAuthentication` and `IsAuthenticated`. Invalid/expired tokens and inactive users are rejected. No session/anonymous authentication fallback is enabled. Feature-disabled requests still authenticate first.
* The existing patient identity is `request.user`; `PatientProfile.user` is a one-to-one relation and `AssessmentResult.user` owns synchronized results. Voice does not call `get_or_create` for a profile. Doctor/staff/superuser status never permits reading another patient's voice context or assessment.
* Client `user_id`, `patient_id`, question wording, option lists, model names, upstream URLs and LLM modes are rejected as unknown fields. Existing assessment references are selected with `filter(user=request.user, pk=...)`; nonexistent and foreign records both produce 404. Their existing `assessment_version()` hash is checked before and after upstream inference.
* Contexts use Django timestamped [signing](https://docs.djangoproject.com/en/5.1/topics/signing/) with a separate `VOICE_CONTEXT_SIGNING_KEY` and versioned salt. They expire after 900 seconds by default (maximum 1800). Tampering is rejected, another owner receives 404, and stale bank/version or expired contexts cannot release upstream output. The payload is signed, not encrypted; it contains identifiers, not clinical history, audio or transcripts. It always requires a current patient JWT in addition to the context token.
* An in-progress client UUID is owner-namespaced by the signed context. It is not evidence of a pre-existing server assessment row. Two patients may use the same UUID without sharing a context or any results. A completed assessment reference is separately ORM-checked.
* Django stores the internal `VOICE_SERVICE_TOKEN`; Android receives neither it nor the signing secret. The upstream URL must be plain HTTP on literal `127.0.0.1` or `::1`, with no credentials/path/query/fragment. DNS hosts, arbitrary upstreams and redirects are not accepted. There is no forwarding of `Authorization` from the patient request, cookies, context tokens, owner IDs or assessment IDs.
* The gateway is opt-in and disabled by default. Missing/short credentials, invalid bounds and the backend's publicly known development `SECRET_KEY` fallback fail closed for voice. Existing JWT configuration and other endpoints are unchanged.
* The client uses the standard library: short connect timeout and a bounded overall watchdog (25 seconds by default, maximum 60), bounded response reads, no redirects, no environment proxy handling and no automatic inference retry. The watchdog shuts down the active socket, including on trickling responses. Internal 401/403 become gateway service-unavailable errors, not patient re-authentication instructions.
* Input is read as a bounded raw stream using Django's [request stream interface](https://docs.djangoproject.com/en/5.1/ref/request-response/#httprequest-objects). No multipart parser, upload handler, audio file, transcript database, patient memory or clinical record write is used. JSON limit is 16 KiB; raw WAV limit is 512 KiB. Duplicate JSON keys, nonfinite JSON values and compressed bodies are rejected. Unexpected exceptions and upstream bodies are not echoed or logged with patient text.
* Responses use `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff` and a UUID `X-Request-ID`. Default user throttles are 12 transcription requests/minute and 60 other voice requests/minute. Cache entries contain only user-scoped throttle timestamps, never audio/transcripts/context bodies. These DRF throttles are approximate admission guards, not an ownership boundary or distributed queue.

## Gateway request flow

1. Authenticate using the existing patient JWT and enforce the voice feature/configuration guard.
2. Issue or validate a signed question context. Resolve the current native question from the generated export and check any completed assessment ownership/version.
3. Validate bounded audio or JSON. For synthesis choose text on the server; for interpretation supply only the current canonical question/options and `purpose:"answer"`.
4. Send one synchronous request with the private service credential and correlation UUID. Do not send patient identity or request-selected model settings.
5. Validate the actual service response: MIME/length/WAV metadata and hash, locale/profile, request ID, bank/revision/question binding, parser source, status/candidate consistency and canonical option membership. Recheck context/assessment after the call.
6. Return a candidate or audio directly with no-store headers. Never confirm, score, save a result, call the agentic pipeline or alter doctor approval state.

## Public endpoint contracts

Prefix: `/api/voice/`. All routes require `Authorization: Bearer <existing patient access JWT>`. Optional `X-Request-ID` must be a UUID. Query parameters are rejected. Context tokens belong in the documented body/header, never URLs. Numeric native question IDs are transported as strings.

### `GET manifest/`

Returns the generated `{schema_version, bank_version, presentation_locale:"en", components:[{id,questions:[{id,prompt,options:[{id,label}]}]}]}` without internal source paths. No voice-service call and no patient data. Use this version with context creation.

### `POST contexts/`

```json
{
  "client_assessment_id":"11111111-1111-4111-8111-111111111111",
  "bank_version":"9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b",
  "component":"prakriti",
  "question_id":"1",
  "locale":"en"
}
```

Optional paired fields: `assessment_id` (existing positive integer ID) and `assessment_version` (its 64-hex content version from the existing assessment API). Neither is required for a new local assessment.

201 response:

```json
{
  "context":"<Django-signed opaque token>",
  "context_id":"22222222-2222-4222-8222-222222222222",
  "expires_in_seconds":900,
  "client_assessment_id":"11111111-1111-4111-8111-111111111111",
  "bank_version":"9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b",
  "locale":"en",
  "revision":0,
  "question_locale":"en",
  "question":{
    "component":"prakriti",
    "id":"1",
    "prompt":"What is your skin usually like?",
    "options":[
      {"id":"A","label":"Dry or rough skin that absorbs oil quickly."},
      {"id":"B","label":"Soft, warm skin that may develop pigmentation, pimples, or moles."},
      {"id":"C","label":"Oily, clear skin that absorbs oil slowly."}
    ]
  }
}
```

Locales accepted: `hi`, `hi-IN`, `en`, `en-IN`, `en-US`, normalized to `hi`/`en`. A new question/language requires a new context. `revision:0` is the immutable context's binding, not a server-owned progress/CAS revision.

### `POST transcribe/`

```http
Authorization: Bearer <patient JWT>
X-Voice-Context: <context token>
Content-Type: audio/wav
Content-Length: <bounded byte length>

<raw canonical mono PCM16 WAV bytes>
```

Accepts `audio/wav` or `audio/x-wav`, canonical 44-byte PCM header, exactly 16 kHz mono/16-bit, 1–15 seconds, at most 512 KiB. Checks RIFF/data lengths, byte rate, block alignment and trailing data; no implicit resampling. The context determines language. This maps to FastAPI `POST /api/v1/transcribe?locale=hi|en` with only WAV bytes and the internal credential; Hindi fallback is not automatically selected.

200 response includes `{request_id,context_id,client_assessment_id,bank_version,locale,revision,question:{component,id},status,transcript,profile,duration_seconds}`. `status` is `transcribed` or `no_speech`; silence never selects an answer. Profile is the expected primary IndicConformer/English Whisper identifier. No transcript is persisted.

### `POST synthesize/`

```json
{"context":"<context token>","purpose":"question"}
```

`purpose:"question"` speaks the server-resolved prompt and ordered options. `purpose:"option"` requires `option_id` and speaks the canonical label with an explicit confirmation question. `purpose:"instruction"` requires `instruction:"answer_prompt"|"retry"|"confirmation"` and selects a fixed localized instruction. No arbitrary `text`, SSML, option wording or voice profile is accepted.

FastAPI receives only `{locale,text}` at `POST /api/v1/synthesize`. Response is validated binary `audio/wav` with its native sample rate, plus gateway headers `X-Audio-Sample-Rate`, `X-Audio-Duration-Seconds`, `X-Audio-SHA256`, `X-Voice-Context-ID`, `X-Voice-Bank-Version` and correlation/no-store headers. Output is limited to valid mono PCM16 WAV, at most 8 MiB / 120 seconds. No disk/audio URL is created. Hindi question/option purpose returns 422 `translation_unavailable`; fixed Hindi instructions can use MMS now.

### `POST interpret-answer/`

```json
{"context":"<context token>","transcript":"option two"}
```

Django resolves the snapshot from the native export and sends FastAPI `/api/v1/interpret-answer`:

```json
{
  "locale":"en",
  "transcript":"option two",
  "bank_version":"9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b",
  "revision":0,
  "purpose":"answer",
  "question":{"component":"prakriti","id":"1","prompt":"<native prompt>","options":[{"id":"A","label":"<native label>"},{"id":"B","label":"<native label>"},{"id":"C","label":"<native label>"}]}
}
```

200 public response includes the context/assessment UUID/bank/language/question/correlation bindings and:

```json
{
  "status":"matched",
  "candidate_option_ids":["B"],
  "option_id":"B",
  "requires_confirmation":true,
  "source":"deterministic",
  "reason":"explicit_option_command",
  "command":null
}
```

Other domain outcomes remain HTTP 200: `ambiguous`, `no_match`, `error`, `command`. Ambiguity has two or more distinct allowed IDs, no selected ID and no confirmation flag. Negated choices/incidental numbers do not select. Allowed commands are repeat/stop/pause/back. Invalid or unknown IDs, including `tikshnagni` for Agni question 8, inconsistent flags, wrong bank/question/request binding or non-deterministic sources produce 502. Extra upstream fields are not forwarded.

The gateway never sends `question_help`, conversation history or a free-form LLM mode. Ollama cannot select an assessment option/result through these routes. No confirmation receipt, score or record write follows a matched result.

### `GET capabilities/`

Authenticated, filtered FastAPI capability proxy. Returns `protocol:"synchronous-v1"`, correlation ID, bank version, `input_locales:["hi","en"]`, `question_locales:["en"]`, primary `asr`/`tts` profile states, `question_help:false` and `stores_audio:false`. No upstream URL, service secret, machine paths or raw daemon/model diagnostics are exposed. Unavailable upstream returns a structured error; the separate manifest route remains available without inference.

### Error envelope

```json
{
  "error":{"code":"voice_unavailable","message":"Voice request could not be completed.","retryable":true},
  "request_id":"33333333-3333-4333-8333-333333333333"
}
```

| HTTP | Representative gateway codes |
| --- | --- |
| 400 | `invalid_request`, `invalid_context`, `unknown_question`, `invalid_option`, `invalid_audio` |
| 401 / 403 / 404 | `unauthorized` / `forbidden` / `not_found` (foreign and absent resources indistinguishable) |
| 409 / 410 | `bank_mismatch`, `stale_assessment` / `context_expired` |
| 413 / 415 / 422 | `payload_too_large` / `unsupported_format` / `unsupported_language`, `translation_unavailable`, `prompt_too_large` |
| 429 | `rate_limited` or upstream `queue_full`, bounded Retry-After header |
| 502 / 503 / 504 | `upstream_invalid` / `voice_disabled`, `voice_unavailable`, `manifest_unavailable` / `voice_timeout` |
| 500 | Sanitized `internal_error`, with no raw exception/credential/transcript |

Request IDs are correlation IDs, not idempotency keys. Explicit retries may repeat inference; they cannot duplicate a clinical write because these routes do not perform one.

## Actual verification

Runtime used: existing `backend/.venv`, Python 3.13.14, Django 5.1.4, DRF 3.15.2, SimpleJWT 5.3.1. These are observed installed versions, not the Python 3.12/newer dependency declarations in requirements. No environment upgrade was attempted. Test settings explicitly skip `.env` and use a disposable **in-memory SQLite** database, synthetic users/credentials and local-memory rate counters; no live PostgreSQL or SQLite file is opened.

Final command from `D:\VedAmrit`:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:VEDAMRIT_SKIP_ENV_FILE = '1'
$env:PYTHONPATH = 'D:\VedAmrit\scripts'
& backend/.venv/Scripts/python.exe -B backend/manage.py test apps.voice_gateway.tests apps.voice_gateway.test_phase3_contract apps.agentic_reports.test_assessment_sync apps.agentic_reports.tests apps.agentic_reports.test_draft_generation --settings=voice_gateway_test_settings --noinput --verbosity=1
```

**102 tests discovered/run: 100 passed, 2 skipped, 0 failures/errors; 4.264 seconds of test execution.** All 37 new gateway/client/contract tests passed. The 65 existing regressions contributed 63 passes and two pre-existing opt-in real-agent/RAG smoke skips (`RUN_AGENTIC_REAL_SMOKE` was not enabled). Expected negative-case HTTP log lines are not test failures.

Coverage includes:

* Real JWT checks: missing/invalid/expired tokens, inactive users, feature/configuration failure, strict request fields and owner filtering. Other users/staff/superusers cannot reuse contexts; identical client UUIDs remain owner-isolated.
* Context tamper/expiry/stale bank, completed assessment ownership/content version, post-inference assessment change and canonical native IDs/options.
* Mocked service contracts: supported hi/en primary routing, malformed/oversized/truncated/stereo/wrong-rate/WAV duration, incorrect MIME, JSON bounds/duplicates, ambiguous/negated/incidental-number responses, noncanonical option IDs, response mismatches, synthesized WAV/hash/profile validation, downtime and timeouts.
* Real local fake-HTTP server verifies a trickling response is interrupted by the overall watchdog. No model is involved.
* Storage assertions: no SQL INSERT/UPDATE/DELETE/CREATE during voice operations; no new profile/assessment rows; disk/file upload handlers are blocked; rate cache contains neither fixture transcripts nor audio. Errors/logs do not contain synthetic sensitive text, context credentials or the internal token.
* Fresh subprocess import audit: gateway modules import with ML/audio/voice-service packages blocked and file writes, SQLite connections, sockets and subprocess launches forbidden. The temporary working directory remains empty.
* A separate **real HTTP contract test** starts the unchanged Phase 3 FastAPI app with **all model profiles disabled**, using its existing Python 3.11 environment. Actual deterministic option mapping, ambiguity, negation/incidental numbers, capabilities, silence and model-unavailable synthesis/transcription responses pass through the Django gateway. No AI inference/hardware/weight download occurs. That test is skipped if the existing separate voice API environment is absent; it ran and passed here. Its temporary server/process tree is stopped afterward.

Additional checks passed:

* `manage.py check --settings=voice_gateway_test_settings`: no issues.
* `manage.py makemigrations voice_gateway --dry-run --check --settings=voice_gateway_test_settings`: no changes detected.
* Kotlin runtime exporter `--check`: exact generated export, 21/21/11 questions, current digest.
* AST syntax checks for the 14 new Python source/test/script files; Git whitespace check.
* Preservation hashes described above; no temporary Phase 3 contract server remains running.

Use the explicit module labels shown. The checkout's `apps` root is a namespace package; an initial package-only discovery invocation hit Python 3.13's `apps.__file__ is None` discovery issue before tests ran. The explicit module invocation passed without changing unrelated package layout. No live ASR/TTS model run was needed or claimed in Phase 4; those measurements remain in the Phase 3 report.

## Local startup requirements

1. Run Django and the Python voice API on the **same host**. Keep the Python API's supported launcher bound to `127.0.0.1:8765`, with one API worker and explicitly selected already-approved model profiles. Its `VOICE_SERVICE_TOKEN` must match Django's value. Refer to the unchanged Phase 3 startup instructions; do not install/download models as part of this phase.
2. Configure the existing backend environment with the added `.env.example` keys, using real server-only secrets:

```dotenv
VOICE_GATEWAY_ENABLED=true
VOICE_SERVICE_URL=http://127.0.0.1:8765
VOICE_SERVICE_TOKEN=<same private token as the Python service>
VOICE_CONTEXT_SIGNING_KEY=<independent random secret of at least 32 ASCII characters>
VOICE_SERVICE_TIMEOUT=25
VOICE_CONTEXT_MAX_AGE=900
```

Keep both secrets out of Android, source control, command-line URLs and logs. Use the existing properly configured Django/JWT secret and `DJANGO_DEBUG=False`; the known development fallback is rejected for voice. Do not load isolated test settings when using real accounts. No actual `.env` was edited during this task.

3. Start the backend through its existing environment/configuration, for example:

```powershell
& backend/.venv/Scripts/python.exe -B backend/manage.py runserver 127.0.0.1:8000
```

No new voice migration is required. Existing project migrations must already be applied through the normal deployment process. Authenticate through the existing login endpoint, fetch the manifest, create a question context and call the gateway with the patient's JWT. Only Django is the client-facing origin; Android never receives the internal token or voice-service address.

## Limitations and decisions before broader deployment

* This phase supports the actual synchronous API. It does not add signed job grants, mTLS, Redis sessions/CAS, cancel/poll/audio-ID endpoints, one-time confirmations, replay deduplication or server-owned assessment progression. Contexts are immutable and replayable by their authenticated owner until expiry. There is no server-side context revocation list; future clients must reject responses for a context/question they have left. No result is auto-committed.
* Network/remote-worker deployment is deliberately blocked by literal-loopback configuration. Moving inference off-host requires a separately reviewed private transport/authentication protocol. Do not assume context signatures implement the plan's service-grant claims or asynchronous semantics.
* Hindi clinical question/option translations are not present in the authoritative source. Reviewed translation work is required before Hindi question playback; Hindi input and fixed Hindi prompts work now. The voice project's mismatched bilingual bank was not imported.
* Configure the serving stack with a request-body cap (512 KiB for voice), body/header receive deadlines and no request-body logging. The gateway's outbound deadline does not control a WSGI server's incoming slow-upload timeout. Normal accepted raw bodies stay in memory and bypass Django upload handlers; a reverse proxy or an ASGI server may otherwise buffer/spool a large request **before** the view runs. Disable disk request buffering or keep its memory cap above the accepted bound. This external buffering behavior is not covered by application-only storage assertions.
* UserRateThrottle is approximate and cache-dependent. Coordinate capacity/rate controls with the serving stack for multiple Django workers; the Python service separately rejects occupied/full model capacity. No queue or automatic retry is fabricated here.
* SQLite regressions validate JWT/ORM/permission behavior; no PostgreSQL concurrency/exclusion or production load claim is made. Full deployment dependency locking, an isolated production service account and multi-model memory/load qualification remain outside these gateway tests.
* No Android network/UI integration or Kotlin scoring/result change was made. Existing assessment synchronization, plan generation and doctor approval rules remain authoritative and passed the selected regressions. Stop after Phase 4.
