# Task 4.4B — Android appointment booking

## Audit and implementation plan (before code edits)

Read `appointment-booking-backend.md` and `doctor-directory.md`. Reuse Community
Care navigation, public verified doctor DTOs, Material/VedAmrit components,
`ApiClient.createAuthenticatedApi`, JWT refresh and patient-bound requests. Public
availability has a separate anonymous client. The backend exposes no separate
public rollout flag: a valid future availability response is required before a
new booking action is offered; an empty response cannot distinguish disabled
rollout from absent/fully booked availability.

1. Add exact booking DTOs and public/private Retrofit interfaces; no backend edits.
2. Implement patient-bound state, response/session guards, stable request UUIDs and
   saved unfinished-request metadata. Never persist appointment/profile payloads.
3. Integrate profile availability, hospital/date/time choice, review/submission,
   My Appointments, details and confirmed cancellation into Community Care. Keep
   REQUESTED distinct from CONFIRMED and suppress new booking actions when no
   eligible future slots are returned.
4. Add isolated state/HTTP/UI tests, live read-only unavailable checks, debug build
   and connected-device install. Preserve live verification, booking settings,
   migrations, patient/agentic records and unrelated Android flows.

## Implemented screens and navigation

Community Care now includes **Appointments** beside the existing verified doctor
directory and hospital map. Its overview shows real public availability or the
explicit unavailable state, plus **Browse verified doctors** and **My Appointments**.
The doctor directory also has a My Appointments entry.

On a verified doctor profile, availability loads when the profile loads, including
when the appointment footer is off screen. The profile offers **Book Appointment**
only with a current patient session and valid future slots returned for that
doctor's eligible verified affiliations. Anonymous users with available slots see
**Sign in to book**. Empty/error responses offer no new booking action. In the live
deployment the screen reads:

> Booking is unavailable. No eligible consultation slots are available.

The patient flow is:

1. Choose a doctor through the existing verified directory.
2. Choose a hospital affiliation, date and returned time slot. Dates and times come
   from Django; no production fixture/calendar/availability is generated locally.
   Hospital/date controls scroll horizontally; consultation times scroll vertically.
3. Review doctor, hospital, date, time/UTC offset and IANA timezone. The review
   explains that this is a request and the hospital must confirm it; no payment is
   collected. **Confirm appointment request** submits once while controls are busy.
4. A REQUESTED response displays **Appointment requested** and **awaiting hospital
   confirmation**. Only an actual CONFIRMED response displays Confirmed. All six
   backend statuses are supported.
5. My Appointments groups loaded records into **Upcoming** (active and not ended)
   and **Past and closed** (past or terminal, including future cancellations).
   **More appointments** loads the next numbered backend page.
6. Opening an appointment fetches current detail/revision. **Cancel appointment**
   appears only for a REQUESTED/CONFIRMED record before its start. A confirmation
   dialog supports **Keep appointment** and **Yes, cancel appointment**. Cancellation
   feedback appears only after the server returns CANCELLED.

Back navigation returns from review to available times, from detail/result to My
Appointments, and from the appointment area to the existing Community Care context.
Screen changes reset scroll position. Returning to the doctor profile refreshes
the public profile and availability. Background/resume rechecks session, history
and availability; an unsubmitted review returns to refreshed slot selection.
Headings, standard labelled controls, selected-slot semantics and announced loading/
error feedback use the existing Material/VedAmrit theme.

## API integration and state ownership

New components:

- `network/BookingApi.kt`: separate `BookingAvailabilityApi` and patient-only
  `BookingPatientApi`. No activation, management or verification client routes.
- `network/dto/BookingDtos.kt`: exact public slot, private appointment, creation
  and cancellation JSON fields. No patient identity/phone/health DTO fields added.
- `booking/BookingRepository.kt`: HTTP/error mapping, session checks before/after
  every private request, generic safe errors with no response bodies/URLs/tokens.
- `booking/BookingViewModel.kt`: selection, request recovery, list/detail/cancel,
  request-generation guards and clearing private state on session changes.
- `booking/BookingPendingStore.kt`: minimal, atomic, account-partitioned unfinished
  request metadata in `Context.noBackupFilesDir`; no appointment payload cache.
- `booking/BookingFactory.kt`, `BookingTime.kt`, `AppointmentScreen.kt`: production
  client/session construction, API-24-compatible time handling and Compose screens.

The existing `ApiClient` now exposes its anonymous Retrofit builder generically;
the authentication builder's behavior is retained. Private booking calls reuse
`createAuthenticatedApi`, AuthInterceptor, JWT refresh and its captured expected
patient key. AuthTokenStore adds a token-free change observer; it does not change
token persistence or the authentication protocol.

| API | Android use |
| --- | --- |
| `GET /api/booking/availability/` | Anonymous. Exact `doctor_id`, `hospital_id`, `page`, `page_size` query fields; no JWT or MapTiler key. Initial backend window is now through 31 days. |
| `POST /api/booking/appointments/` | Authenticated. Exactly `{slot_id, idempotency_key}`; patient identity is never supplied by Android. Both 201 creation and 200 replay are accepted. |
| `GET /api/booking/appointments/` | Authenticated, numbered paginated own appointments. Server-supplied `next` is used only as a presence flag; its URL is never followed. |
| `GET /api/booking/appointments/{id}/` | Current own detail and cancellation revision; unavailable/mismatched/malformed detail clears old data. |
| `POST /api/booking/appointments/{id}/cancel/` | Exactly `{expected_revision, reason:"PATIENT_REQUEST"}`; current loaded revision, no editable patient/doctor/hospital or health notes. |

The app supports loading, empty, offline, malformed response, 400, 401, 403, 404,
409, 503 and other backend failure paths. It never renders private error bodies.
After a failed availability request, including a later page, previously loaded
slots are discarded so they cannot remain selectable. Slot IDs, selected doctor/
affiliation, capacity one, valid offsets/timezone and future interval are checked
locally; the backend remains the authoritative booking/eligibility validator.

Timestamp parsing accepts explicit-offset/Z RFC3339 values and Django fractional
seconds, rejecting naive timestamps and invalid zones. Presentation uses the
returned IANA timezone and displays numeric offsets so DST folds are unambiguous.
No new dependency or minimum-SDK change was required.

## Retry, cancellation and account safety

A UUID is generated **once after review confirmation**, durably retained before
the first POST, and reused on uncertain retries. Duplicate taps are blocked while
submitting. JWT refresh can replay the POST only with the identical request body/
UUID through the existing session-bound authenticator.

Only the unfinished `{account hash, slot ID, UUID}` is retained, in an atomically
written app-private **no-backup** file partitioned by backend/account. Fetched
appointments, names, times and profile data are not written to it. Metadata survives
view-model/process recreation and remains owned by that account after logout; a
different account cannot see or submit it. An unowned/other-account record is not
restored. No credentials are included in the metadata.

If an outcome is uncertain, **Check previous request** explains that it may have
reached the hospital. **Retry same request** resolves the existing confirmed user
intent using the original key; it is not a new slot selection. **Check My
Appointments** is also available. A fresh booking intent cannot replace the
unresolved one. No POST is automatically sent on process restoration/resume.
Backend rollout/eligibility restrictions still apply to retries; 503 remains a
visible unavailable error and cannot activate booking.

Successful/replayed responses clear pending metadata only after validation and
session checks. A definitive slot conflict/invalid/not-found response clears the
intent, refreshes available times and asks the patient to choose again. Returning
from the screen does not imply server-side cancellation.

Cancellation sends the fresh revision and waits for the backend. A 409 reloads
detail and asks the user to review its latest state; it never silently sends a
second cancellation. An uncertain cancellation response removes stale details;
retry performs a GET before any further cancellation. Terminal/past appointments
offer no cancel action.

Private calls are pinned to the captured backend/patient. Token-change observation,
pre/post-response ownership checks and generation guards discard stale/in-flight
responses after logout/account switching. Private lists/details and selections are
cleared, including on 401/403. No anonymous private call is attempted without an
owned session. The sign-in action uses the existing logout/login navigation
boundary so another login cannot inherit the previous patient's global onboarding/
name preferences; existing account-partitioned health/diet/report storage remains.

## Live restrictions and deployment dependencies

No backend source, migration, verification, hospital booking flag, permission or
live business record was changed in Task 4.4B. Existing Task 4.4A working changes
were retained. No payment collection or admin activation UI was added.

UDR-001 remains **DRAFT**, revision **3**, location **APPROVED**, candidate **61**,
coordinates **24.588336, 73.679142**, booking **False**. All live hospitals remain
unverified with booking disabled. No real doctor/hospital/appointment was fabricated
or approved for positive-path tests.

Real booking remains blocked by the rollout requirements in
[the backend guide](appointment-booking-backend.md): reviewed migrations, API
deployment opt-in, genuine credential/hospital verification and affiliation,
explicit authorized hospital activation, and future provider slots. The Android
client cannot enable or bypass any of these. Existing framework-security rollout
work remains as documented there.

The availability API intentionally returns the same empty page for disabled
deployment and for no eligible free slots. Android therefore reports unavailable
without claiming which prerequisite failed. The UI currently browses the backend's
default **31-day window**, with pagination and date filtering over loaded slots;
it does not implement later-window calendars, waitlists, recurring schedules,
notifications, payments or staff appointment management.

The debug build uses `http://127.0.0.1:8000/` and
`adb reverse tcp:8000 tcp:8000`. A local loopback Django development server was
started for read-only live verification without applying migrations. Saved LAN and
MapTiler configuration were not edited; keys were not printed or copied to source.

## Validation

Completed on **28 October 2026 (Asia/Kolkata)**.

| Check | Final result |
| --- | --- |
| Android unit tests | **201 passed**, 0 failures/errors/skips; includes 19 new booking-state/time tests and 6 new HTTP/session-contract tests. |
| Connected OnePlus CPH2619 / API 35 | **20 passed**, 0 failures/skips: 11 booking tests, 5 doctor-directory regressions and 4 hospital/map regressions. |
| Debug and instrumentation APK | Built successfully and installed with `adb install -r`; existing app data retained. Installed app APK SHA-256 matches the final build. |
| Live booking UI | Real `/api/booking/availability/` returned **200, count 0**. Unavailable text displayed; no Book Appointment or confirmation action appeared. |
| Live directory/map | Verified doctor/public hospital lists stayed empty. Existing real MapTiler, coordinate nearby/empty states and isolated native-marker test passed. |
| Lint | Existing **3 errors, 115 warnings, 1 hint**. No booking-specific findings. |
| Live preservation | All **10** protected directory/permission model digests matched; existing patient/agentic/clinical counts and timestamp metadata matched. Live migration-history digest unchanged; enabled live hospitals **0**. |

Booking device tests cover profile entry, hospital/date/slot choice, review/request,
disabled duplicate taps, uncertain submission with the same UUID, conflict refresh,
upcoming/past list, fresh detail, cancellation confirmation/keep/cancel, cancellation
revision conflict, empty/server/unauthorized/offline states, account switching,
atomic no-backup pending storage, token-change observation and the live unavailable
screen. Positive paths use only MockWebServer and isolated synthetic identities.
The hospital-selection test exposed lazy-footer initialization/scroll timing; the
availability check now runs at profile level and the complete final run passed.

The live booking check was anonymous/read-only and did **not** fetch private
patient appointments or read/change the owner's saved JWTs. Its My Appointments
entry showed the sign-in state. Authenticated 503/permission/expired-session and
positive private flows were verified with isolated HTTP fixtures, not real patient
records. The task-owned loopback server log contained only GET requests during
verification; no live appointment creation/cancellation or activation was attempted.

Private preservation uses counts/timestamp maxima, **not private field contents**;
it cannot prove every private value independently of timestamps. Database audit
queries used REPEATABLE READ, READ ONLY. There was no database reset, migration,
role change, business-data write, commit or push by this task.

Known lint errors remain `agentic/PublicPdfDownloads.kt:55` (API 29 call),
`res/values/themes.xml:8` (API 29 attribute), and `PatientProfileScreen.kt:955`
(ViewModel construction inside a composable). They were not changed/suppressed.

APK: `app/build/outputs/apk/debug/app-debug.apk`.
SHA-256: `5804e66034f66bfc0fdcdbe70ee0e56dc2286fd32d04238d5195ea5b4867a35e`.
Application ID: `com.vedamrit`. The test APK was also installed.

Evidence: [sanitized UI/build/preservation report](import-reports/android-appointment-booking-validation.json).
Logs: `build/android-booking-build.txt`, `build/android-booking-device-tests.txt`,
`build/android-booking-lint.txt`; final unit XML results are under
`app/build/test-results/testDebugUnitTest/`. Read-only snapshots are
`build/android-booking-db-before.json` and `build/android-booking-db-after.json`.
Synthetic requested/cancelled and real unavailable screen captures were inspected
under `build/android-booking-device-evidence/`.

Reproduction from the project root, using configured ignored MapTiler settings
and an unlocked connected phone:

```powershell
.\gradlew.bat --offline '-PagenticApiBaseUrl=http://127.0.0.1:8000/' :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest
adb -s 6dea27cd reverse tcp:8000 tcp:8000
adb -s 6dea27cd install -r app/build/outputs/apk/debug/app-debug.apk
adb -s 6dea27cd install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s 6dea27cd shell am instrument -w -r -e verifyLiveBooking true -e verifyLiveDoctorDirectory true -e verifyFixtureCareMap true -e verifyLiveCareMap true -e class com.example.vedaahar.booking.AppointmentScreenTest,com.example.vedaahar.care.DoctorDirectoryScreenTest,com.example.vedaahar.care.CommunityCareScreenTest,com.example.vedaahar.care.VerifiedHospitalFixtureMapTest,com.example.vedaahar.care.LiveCareMapTest com.vedamrit.test/androidx.test.runner.AndroidJUnitRunner
```

**Task 4.4B UI implementation and validation are complete. Real appointment
booking remains unavailable until the legitimate backend rollout and provider
approval prerequisites are completed.**
