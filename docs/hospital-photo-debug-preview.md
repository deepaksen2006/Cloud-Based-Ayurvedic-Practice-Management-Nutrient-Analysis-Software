# Task 4.2G — local Android candidate-photo preview

Validated **28 October 2026, Asia/Kolkata**. **PASS for local debug preview.**
Both supplied Udaipur JPEGs were displayed against real search results on the
connected OnePlus. **Neither photo is approved for public/release use.**

## Scope and implementation

The opt-in Gradle property `-PlocalHospitalPhotoPreview=true` copies exactly these
two existing files into generated **debug-only** APK assets:

| Exact external OSM identity | Original file | Caption | Original dimensions |
| --- | --- | --- | --- |
| `osm:node:6734493685` | `udaipur/node_6734493685.jpg` | Debug photo preview | 515 × 388 |
| `osm:node:7686699318` | `udaipur/node_7686699318.jpg` | Unverified photo | 194 × 259 |

Mapping uses the canonical OSM type and numeric ID, never the hospital name.
It only decorates matching real external results returned by the existing API;
it does not create listings or modify response DTOs. Internal/bookable/invalid
rows cannot resolve a candidate. A normally approved public photo takes precedence.
Other OSM identities, including Jaipur results, retain their existing behaviour.

The property defaults to **false**. The debug source-set resolver additionally
checks its generated BuildConfig flag. The **release source-set implementation
always returns null**, and the generated candidate asset directory is attached
only to the debug source set. A release check with the global preview property
set to true still resolved no candidate and contained no candidate assets.

Coil decodes `Size.ORIGINAL`; Compose renders `ContentScale.Inside` (scale down
only). The packaged image bytes/checksums match the originals. The second image
was not enlarged, regenerated or edited. Its unresolved dispensary identity is
explicitly labelled **Unverified photo**, including an accessible description.
Its association with Dr. Yogeshwar's clinic remains unconfirmed.

Changed Android components: `app/build.gradle.kts`, `FindHospitalsScreen.kt`,
the shared `CandidateHospitalPhoto` value, separate debug/release
`CandidateHospitalPhotos.kt` resolvers, variant unit tests, Community Care UI
tests and the live finder test. No new dependency was introduced.

## Public approval and data safety

The existing Django photo system, public discovery API and approval criteria
were not changed. The active manifest remains seven DRAFT entries with false
identity/rights attestations and blank approval hashes. Its checksum remained
unchanged during this preview task. Public local-photo serving stays disabled.
Both candidate image endpoints returned **404**; real API results retained null
`local_photo` fields. The preview reads APK assets, never a Django image route.

Release builds continue showing placeholders for these candidates until normal
identity/rights/file approval succeeds. The second photo still fails the public
minimum-width validation. The unresolved source/permission requirements in
[the photo review](hospital-photo-mapping.md) remain applicable to publication.

NextGIS discovery, MapTiler location search, card controls, Maps Directions,
doctor directory and appointment workflows were preserved. There are no new
booking actions or changes to authentication, diet, PDF or agentic production code.

Read-only PostgreSQL before/after comparisons matched all **10 protected
hospital/doctor/permission/audit model digests**, tracked private counts/maximum
timestamps and migration history. Private field contents were not compared.
UDR-001 remains **DRAFT**, revision 3, location APPROVED, candidate 61, coordinates
**24.588336,73.679142**, booking false. All **12** live hospital booking flags
remain false. No live business records, permissions, schema or approvals were
changed; no migrations, reset, commit or push were performed.

## Verification

| Check | Result |
| --- | --- |
| Django photo/discovery regression | **47 passed**, isolated in-memory SQLite |
| Android debug unit suite, preview enabled | **226 passed**, zero failures/skips |
| Preview-disabled debug gate | **4 passed**, flag off resolves no candidate |
| Release gate | **1 passed**; release source compiled and assets merged with no candidate files, even with preview property true |
| OnePlus CPH2619 / API 35 | **28 passed, 2 skipped, 0 failed**, 30 cases discovered |
| Real Udaipur search | **2** genuine API listings; both candidate assets successfully decoded/displayed; correct captions; screenshots visually inspected |
| Real Jaipur search | **5** genuine API listings; all retained placeholders |
| Directions | Actual `ACTION_VIEW` launch to `com.google.android.apps.maps`, with the selected real coordinates, in both cities |
| Build/install | Debug app/test APKs built and installed with `adb install -r`; app data retained; installed APK hash matches build |

The device run comprises 12 Community Care cases, 4 doctor fixture/navigation
cases, 10 appointment fixture/session cases and 2 real-city searches. The two
skipped cases are explicitly opt-in **live doctor-directory** and **live booking**
checks; they were not enabled. Do not count them as passes.

The additional synthetic-listing UI test uses MockWebServer JSON with the exact
candidate IDs and the actual local APK images. It confirms both load without
approval metadata and makes **no image HTTP requests**. The two real-city cases
separately use the production finder/model and actual MapTiler → Django/NextGIS
responses, respecting the existing provider cache. They are not mock listings.
The photo-loaded assertions wait for decoder success, not merely an image node.
All real result cards and the last Directions button's bottom-bar clearance were
checked. Udaipur Directions used **24.5885570,73.6795457**; Jaipur used
**26.8908180,75.8176907**. No paid directions API is involved.

The release test used `https://example.invalid/` only to satisfy release URL
configuration during local compilation/testing. No release APK was installed or
deployment readiness claimed. Lint was not rerun: the prior Stage A errors remain
`PublicPdfDownloads.kt:55` (API 29), `themes.xml:8` (API 29 attribute) and
`PatientProfileScreen.kt:955` (ViewModel construction); no lint fixes are claimed.

## Reproduce the local build

Start the existing database-disabled discovery preview on port 8011 and keep the
phone connected/unlocked. Do not change provider keys or public approval flags.

```powershell
.\build\readiness-venv\Scripts\python.exe scripts/run_hospital_finder_preview.py
# In another shell:
.\gradlew.bat --offline '-PagenticApiBaseUrl=http://127.0.0.1:8000/' '-PhospitalDiscoveryApiBaseUrl=http://127.0.0.1:8011/' '-PlocalHospitalPhotoPreview=true' :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest
adb -s 6dea27cd reverse tcp:8011 tcp:8011
adb -s 6dea27cd reverse tcp:8000 tcp:8000
adb -s 6dea27cd install -r app/build/outputs/apk/debug/app-debug.apk
adb -s 6dea27cd install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s 6dea27cd shell am instrument -w -r -e verifyLiveHospitalFinder true -e requireLiveHospitalResults true -e verifyCandidateHospitalPhotos true -e verifyLiveHospitalDirections true -e class com.example.vedaahar.care.CommunityCareScreenTest,com.example.vedaahar.care.DoctorDirectoryScreenTest,com.example.vedaahar.booking.AppointmentScreenTest,com.example.vedaahar.care.LiveHospitalFinderTest com.vedamrit.test/androidx.test.runner.AndroidJUnitRunner
```

The discovery preview has database access disabled and only serves public routes.
Other features retain the existing port-8000 configuration; its server was not
started or repointed during this task. USB forwarding is local debug configuration.
The existing preview interpreter's prior ML-package fallback remains a development
environment limitation, not a clean production dependency installation.

Debug APK: `app/build/outputs/apk/debug/app-debug.apk`.
SHA-256: `cf3d7b148648830c7a163059e0bba3c689497afad00095eb3788382d5662c695`.

Evidence: [sanitized report](import-reports/hospital-photo-debug-preview.json),
`build/hospital-photo-preview-evidence/` screenshots and real-result JSON,
`build/hospital-photo-preview-device-tests.txt`, unit/release/build logs with the
same prefix, and the original-byte comparison in
`build/hospital-photo-preview-apk-assets.json`.
