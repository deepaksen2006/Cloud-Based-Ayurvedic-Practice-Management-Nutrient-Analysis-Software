# Hospital photograph mapping - Task 4.2G

## Current local debug exception

At the owner's explicit request, an **opt-in local Android debug preview** now
displays the two existing candidates by exact OSM node ID. The second is labelled
**Unverified photo** and is not enlarged. Both were verified on OnePlus against
real Udaipur search results. Release/public approval remains blocked and no
manifest approval or public API change was made. Jaipur retains placeholders.
See [implementation and current tests](hospital-photo-debug-preview.md): 226 debug
unit tests, 47 Django tests and 28 OnePlus cases passed; 2 opt-in live doctor/booking
cases skipped. The separate release gate/asset-exclusion check also passed.

## Stage B review — 28 October 2026

**Two supplied photographs inspected; zero approved.** The ignored active
`backend/hospital_images/manifest.json` now exists with all seven entries DRAFT.
User-supplied source leads are recorded, explicitly marked unconfirmed; photographer,
copyright owner, licence/permission and required credit remain unknown/blank.
Human approval attestations and approval hashes
remain blank/false. Local photo serving remains disabled. Udaipur and all Jaipur
public/release results must retain placeholders. The separate opt-in local debug
preview above does not confer approval.

Both originals decoded as single-frame JPEGs. Their names were corrected from
`udaipurnode_<id>.jpg.jpeg` to the expected `node_<id>.jpg`, within the Udaipur
folder. This changed filenames only, not image bytes. A filename containing an
OSM ID is a proposed mapping, not evidence that the photo depicts that place.

| File / proposed OSM node | Dimensions / bytes | Visual identity finding | Approval blockers |
| --- | --- | --- | --- |
| `udaipur/node_6734493685.jpg` | 515 × 388 / 48,664 | Hindi entrance sign names Madan Mohan Malviya Government Ayurvedic College. This corroborates the college name; it does not independently locate this photograph at the OSM point or establish that this is the hospital patient entrance. | College360 source lead supplied, but exact site association, photographer, copyright owner, licence or explicit app-display permission, public credit and human review remain unresolved. Technical format/dimension checks pass. |
| `udaipur/node_7686699318.jpg` | 194 × 259 / 8,717 | Sign says “Ayurvedic dispensary.” No visible Dr. Yogeshwar name or address establishes the proposed clinic association. | Identity unresolved; usage rights unknown; width below the existing 320-pixel minimum. Obtain a genuine larger original, not an upscaled substitute. Do not approve against Dr. Yogeshwar's node without evidence. |

Candidate original-file SHA-256 values (these are **not approvals**):

```text
node_6734493685.jpg
a66f23ae23b30cefb11f7a25d6547d98195cb5a7a037714984a3008faaadf591
node_7686699318.jpg
d567430efd8f5e1748940a652bdca22fbcf7ade9d85c3389a0a267f134eec9a1
```

Neither file contains EXIF Artist/Copyright tags. Their absence establishes no
rights, and such tags alone would not establish permission anyway. Private EXIF
location/person data was not exported. No image was downloaded, generated,
upscaled or substituted. The generic dispensary was not remapped to another
invented OSM identity. Jaipur has no supplied photographs.

The owner supplied a Google Images link for the first photo, identifying
[College360's facility page](https://college360.co.in/college/Madan-Mohan-Malviya-Government-Ayurvedic-College-And-Hospital-Udaipur-411/facility)
and a CloudFront image reference. The original page's web-tool extract on
28 October exposed only an iframe; no inspectable photograph credit or reuse
licence was obtained. A source-domain search returned no usable results. The
referenced original image was not downloaded. The link is a provenance lead,
not a confirmed licence, copyright-owner identity or exact hospital-entrance
location. Do not assume College360 owns the photograph simply because it hosts it.

For the second photo the owner supplied a
[Justdial source lead](https://www.justdial.com/photos/dr-yogeshwar-ayurvedic-clinic-udaipur-rajasthan-alternative-treatment-doctors-r868298fq7-pc-180578414-sco-99meq2eieqa)
and image bytes. The page was inaccessible through the web tool. Its URL names
Dr. Yogeshwar's clinic, but neither those bytes nor the URL establishes the
dispensary's identity or reuse permission. The owner explicitly confirmed that
the same-facility association cannot currently be established and requested a
placeholder until a genuine larger, identity-confirmed and permitted photo is
provided. That instruction is preserved; no upscaling or approval was performed.

### Information needed from the owner

For the **first** photo, the source lead is now recorded. Still provide the
photographer, copyright owner, exact licence and evidence it covers this image
or explicit permission for public display/resizing in VedAmrit, and the required
public attribution. If personally photographed, identify that fact and the name
to credit. Retain a dated permission reference where applicable.

For the first, confirm the depicted entrance's location and association with
OSM node 6734493685 using the source or a reliable location/owner confirmation.
For the second, identify the exact dispensary and address and supply evidence
connecting it to node 7686699318; otherwise it must not be used for that clinic.
Also provide a genuine original meeting the existing dimension limits. These
second-photo checks are deferred at the owner's request; its placeholder stays.

Only after those checks can an identified human reviewer record the actual
reviewer/date, exact OSM identity, original checksum and earned identity/rights
attestations, then APPROVED. Photograph approval never verifies or publishes an
internal hospital, doctor or booking service.

Stage B validation/test/device results are recorded in
[the Stage B report](import-reports/hospital-photos-4-2g-stage-b-validation.json).
Authentic approved-photo rendering is **blocked**, rather than claimed from
synthetic image tests or successful placeholder display.

### Stage B technical verification

| Check | Result |
| --- | --- |
| Django photo validation | Manifest schema valid; **0 approved**. Normal command exit 0; strict command exit 1, expected for incomplete approvals, undersized second photo and absent Jaipur files. |
| Unapproved image routes | GET and HEAD return **404** for both candidate URLs. |
| Targeted Django tests | **47 passed**: `test_hospital_photos` (19) and `test_discovery` (28), isolated in-memory SQLite. |
| Android unit tests | **222 passed**, zero failed/skipped; test task explicitly rerun. |
| OnePlus CPH2619 / API 35 | **27 passed, 2 skipped, 0 failed**. Eleven Community Care, four doctor fixture/navigation, ten appointment fixture/session tests, and two real-city tests passed. The two opt-in live doctor/booking API checks were not enabled; no claim they ran. |
| Real discovery UI | Udaipur **2**, Jaipur **5** real OSM listings displayed with placeholders. Existing provider cache respected. Last-card Directions buttons cleared the actual bottom bar. |
| Directions | Production ACTION_VIEW helper successfully launched the selected real listing's URL in each city. Udaipur destination **24.5885570,73.6795457**; Jaipur **26.8908180,75.8176907**. No paid directions API. |
| Real approved-photo rendering | **BLOCKED**: no eligible approved photo. Approved synthetic bitmap loading/error/credit tests passed separately; these are not authentic photo evidence. |
| Build / install | Debug app and test APK build tasks succeeded (up-to-date); both installed with `adb install -r`. Installed base APK SHA-256 matches the local build; app data retained. |
| Lint | Not rerun for this manifest/documentation-only stage. Stage A had 3 existing errors, 108 warnings, 1 hint; no lint fixes claimed. |

Installed debug APK SHA-256:
`bac8cc045d8a9ffd0ad2107681ba533211846659165e4dc70d04bc5db5987d0d`.
APK: `app/build/outputs/apk/debug/app-debug.apk`. Device screenshots and JSON:
`build/hospital-photos-4-2g-stage-b-evidence/`. Screenshots were inspected and
show the placeholders. Logs and validator output use
`build/hospital-photos-4-2g-stage-b-*`.

The discovery preview on loopback port 8011 reports `database_access: disabled`
and uses Django's dummy database backend. The app's existing other-feature base
URL remains port 8000; that server was not started or repointed by this stage.
No real private patient requests were used. The USB forwarding is debug-only.

Fresh Stage B before/after PostgreSQL snapshots used repeatable-read, read-only
transactions. All **10 protected directory/doctor/permission/audit model digests**
matched; all tracked private counts/maximum timestamps matched. Migration history
matched. UDR-001 remains **DRAFT**, revision **3**, location APPROVED, candidate
**61**, coordinates **24.588336,73.679142**, booking false; all **12** live hospital
booking flags remain false. No business/schema writes, migration, commit or push
were performed. Private row contents were not compared: this is metadata-level
preservation evidence, not proof that every private field remained unchanged.
The separate historical Stage A PatientProfile timestamp exception below is not
retracted or attributed to a writer by this Stage B comparison.

## Stage A historical baseline

Reviewed 28 October 2026, Asia/Kolkata. The existing configured discovery API
returned these seven genuine OSM records (HTTP 200: Udaipur 2, Jaipur 5). Existing
six-hour public-data caching was respected; provider base timestamp is recorded
in the local API evidence. Search city labels below are not invented `addr:city`
fields: OSM city is blank in all seven records; OSM state is Rajasthan.

**At completion of Stage A, no photographs were supplied or approved.** Each
manifest entry was DRAFT. The active manifest was absent and local photo serving
was disabled. No image file, including an empty JPG, had been created in these folders.

| Search / OSM city | Exact OSM name | Type | ID | Canonical identifier | OSM address | Latitude, longitude | Expected file under backend/hospital_images/ |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Udaipur (search); OSM city: blank | Madan Mohan Malvia Government Ayurveda College and Hospital, Udaipur | node | 6734493685 | `osm:node:6734493685` | Ambamata Scheme - A Rd,Udaipur | 24.588557, 73.6795457 | `udaipur/node_6734493685.jpg` |
| Udaipur (search); OSM city: blank | Dr. Yogeshwar Ayurvedic Clinic | node | 7686699318 | `osm:node:7686699318` | Shri Nagar Colony, Udaipur | 24.5632449, 73.7055814 | `udaipur/node_7686699318.jpg` |
| Jaipur (search); OSM city: blank | Chakrapani Ayurveda Clinic & Research Centre | node | 7698578011 | `osm:node:7698578011` | Shanti Path | 26.890818, 75.8176907 | `jaipur/node_7698578011.jpg` |
| Jaipur (search); OSM city: blank | Ayurvedic Hospital | node | 7698409990 | `osm:node:7698409990` | Krishna Puri, Jamuna Nagar, Sodala | 26.9092879, 75.7706864 | `jaipur/node_7698409990.jpg` |
| Jaipur (search); OSM city: blank | Aayurved Clinic | node | 7694995659 | `osm:node:7694995659` | Shrinath Vihar, Baldeogarh | 26.8985199, 75.885527 | `jaipur/node_7694995659.jpg` |
| Jaipur (search); OSM city: blank | Anurag Ayurveda Clinic | node | 7698135327 | `osm:node:7698135327` | Near Mansarovar Metro Station | 26.8779972, 75.7414491 | `jaipur/node_7698135327.jpg` |
| Jaipur (search); OSM city: blank | Bhagwati Ayurveda & Panchkarma Research Centre | node | 7695123049 | `osm:node:7695123049` | Jagatpura | 26.8097423, 75.8672891 | `jaipur/node_7695123049.jpg` |

Match **type + numeric ID**, never names alone. Names are human review labels.
The similarly named external OSM college/hospital does not verify or publish
internal UDR-001; its separate approved internal coordinates remain unchanged.

See [photo instructions](../backend/hospital_images/README.md) and
[discovery documentation](nearby-hospital-finder.md).

Stage A implements the controlled image endpoint, file/rights/review checks and
compact Android cards. The active endpoint remains disabled and every supplied
example is unapproved. Do not set review attestations or enable the feature until
the actual files and usage rights have been reviewed in Stage B.

The validation command is `python backend/manage.py validate_hospital_photos`;
use `--example` for the draft template or `--strict` to require complete approval.
It never changes the manifest, verification records or database schema.

Stage A checks: Django **302 passed / 10 skipped** (312 run), Android **222 unit
tests passed**, OnePlus **29 UI cases passed**, plus **2 focused real-city cases**
confirming placeholders, last-card bottom-navigation clearance and Maps Directions.
Approved-image rendering passed only with isolated colored bitmap fixtures.
**Authentic photo rendering is pending; no genuine photo was supplied.**

Current debug APK is built and installed with app data retained. The known three
lint errors remain. All protected hospital/doctor/permission digests matched.
**One private-metadata exception was observed:** `agentic_reports_patientprofile`
stayed at two rows, but maximum `updated_at` advanced from
`2026-10-28 05:09:11.520517 UTC` to `2026-10-28 05:58:04.924670 UTC`
(10:39 to 11:28 Asia/Kolkata). Other tracked private counts/timestamps matched.
Nine available request logs did not identify a profile request; the live port-8000
server's request output was not in those files. The cause/writer is **unknown**.
Only counts/timestamps and source code were inspected, not patient field values;
no profile record was edited or reverted by the investigation. Whole-database
or complete private-data preservation is not claimed. UDR-001 remains DRAFT at
its unchanged approved coordinates, and every live hospital booking flag remains false.

Implementation files added/updated for this stage:

- Backend: `apps/community_care/hospital_photos.py`, `hospital_photo_views.py`,
  `test_hospital_photos.py`, and `management/commands/validate_hospital_photos.py`;
  `discovery_views.py`, `urls.py`, backend settings and `.env.example`.
- Local files: the two city folders, `manifest.example.json`, README and Git ignore
  rules. No active manifest or photograph was added.
- Android: `care/FindHospitalsScreen.kt`, `care/LocalHospitalPhotos.kt`,
  `network/HospitalDiscoveryApi.kt`, `LocalHospitalPhotosTest.kt`,
  `CommunityCareScreenTest.kt`, and `LiveHospitalFinderTest.kt`.
- Preview: `scripts/hospital_finder_preview_urls.py` adds only the controlled
  image route; database access remains disabled.
- Documentation: this mapping, `nearby-hospital-finder.md`, and
  [the sanitized validation report](import-reports/hospital-photos-4-2g-validation.json).
