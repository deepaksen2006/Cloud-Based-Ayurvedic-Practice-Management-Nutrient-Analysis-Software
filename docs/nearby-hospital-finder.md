# Community Care and free hospital discovery

Implementation and validation: **28 October 2026, Asia/Kolkata**.

**Task 4.2F status: genuine live discovery verified on the OnePlus — 2 Udaipur
and 5 Jaipur OSM listings.** Django obtained real NextGIS Overpass responses;
Android displayed them and opened Directions for a selected listing in each city.
These are external public listings, not newly verified VedAmrit providers.

**Task 4.2G Stage B:** two owner-supplied Udaipur JPEGs were inspected and renamed
to the expected OSM filenames without changing their bytes. An active DRAFT
manifest and candidate checksums are prepared; **zero photographs are approved**.
The college photo's source lead is College360, but photographer/owner, exact
location and reuse permission are not established. The dispensary photo cannot
be tied to Dr. Yogeshwar's clinic and is too narrow; the owner requested that it
stay unapproved. Public/release Udaipur and all Jaipur photos remain placeholders. See
[the photo review](hospital-photo-mapping.md) and
[Stage B evidence](import-reports/hospital-photos-4-2g-stage-b-validation.json).
Stage B: 47 targeted Django and 222 Android unit tests passed; OnePlus 27 passed,
2 opt-in live doctor/booking checks skipped. Real Udaipur/Jaipur results and
Directions passed; authentic approved-photo rendering remains blocked. Debug APK
was built/installed, with its installed hash checked. No live business/schema
writes were made; the scoped before/after preservation comparison matched.

The later [local Android debug preview](hospital-photo-debug-preview.md), explicitly
requested by the owner, displays those two candidate files from debug APK assets
by exact OSM IDs. It labels the second **Unverified photo** and never enlarges its
source pixels. Real OnePlus searches confirmed both Udaipur images, Jaipur
placeholders and Google Maps Directions. Public API metadata/approval and release
behaviour are unchanged. Current preview checks: 226 Android unit and 47 Django
tests passed; OnePlus 28 passed / 2 opt-in live doctor/booking checks skipped;
release candidate gate and asset-exclusion checks passed.

## Task 4.2F diagnosis and provider review

Checks on 28 October 2026 found:

- DNS resolved the primary and Private.coffee hosts. Both completed verified
  TLS 1.3 handshakes. TLS verification was never disabled.
- HTTP/HTTPS/ALL proxy environment variables, custom CA environment overrides and
  Windows user proxy/PAC flags were unset. This does not rule out transparent
  network intermediaries.
- Private.coffee's landing page returned HTTP 200 in under one second, while its
  interpreter failed even minimal valid queries and a 35-second Jaipur POST
  probe with `ReadTimeout`. The primary returned one non-JSON HTTP 502 and other
  requests timed out. VK Maps interpreter probes also timed out.
- The updated real Udaipur HTTP search tried Private.coffee and VK Maps once
  each, with 25-second read timeouts; both timed out. Django returned HTTP 503 in
  approximately 54 seconds. The subsequent Jaipur HTTP call returned HTTP 503
  from open endpoint circuits without making more provider requests. The earlier
  direct Jaipur network probe failed independently of Django.

For those anonymous-host failures, the problem was at the interpreter
HTTP/transport boundary. A remote service or intermediary problem is consistent
with the observations; its exact remote cause could not be established from this
machine. Provider overload guidance is context, not proof of each timeout.
Increasing the read timeout alone did not restore those services.

A NextGIS endpoint subsequently loaded from ignored local configuration supplied
more precise evidence: a minimal control query succeeded, while the original
Jaipur city query returned an Overpass **query-timeout remark**. It was rejected
as an error, not reported as zero hospitals. Repeated spatial/name scans were
replaced with one bounded local healthcare set followed by Ayurveda filters on
that set. The optimized query returned five Jaipur objects under the **same
8-second/32 MiB limits**, without a remark. The normal Django endpoint then
returned two Udaipur and five Jaipur listings in about 3.25 and 2.87 seconds.
This establishes an additional application query-performance defect and its
successful repair; it does not claim the anonymous providers recovered.

The earlier implementation collapsed these cases into one public error and
retried the same host. It also omitted `amenity=hospital/clinic/doctors` plus
`healthcare:speciality=ayurveda` when a facility had no Ayurveda name or
`healthcare` tag, and did not query `name:en`. Those query-coverage defects are
fixed, but are **not claimed as the cause of the anonymous-host transport outage**.

### Genuine results returned and displayed

Source: configured `overpass.nextgis.com`, standard JSON Overpass responses,
`osm3s.timestamp_osm_base=2026-10-28T04:51:36Z`. Django fetched the two city results
at approximately 10:26 Asia/Kolkata on 28 October 2026. The subsequent device tests
consumed those real responses through Django's six-hour public-data cache, not
MockWebServer or manually inserted fixtures. No live database provider records
were used as discovery input.

| Search | OSM ID / source | OSM name | OSM address | Latitude, longitude | Distance km |
| --- | --- | --- | --- | --- | --- |
| Udaipur | [node 6734493685](https://www.openstreetmap.org/node/6734493685) | Madan Mohan Malvia Government Ayurveda College and Hospital, Udaipur | Ambamata Scheme - A Rd,Udaipur | 24.588557, 73.6795457 | 1.2871 |
| Udaipur | [node 7686699318](https://www.openstreetmap.org/node/7686699318) | Dr. Yogeshwar Ayurvedic Clinic | Shri Nagar Colony, Udaipur | 24.5632449, 73.7055814 | 2.6039 |
| Jaipur | [node 7698578011](https://www.openstreetmap.org/node/7698578011) | Chakrapani Ayurveda Clinic & Research Centre | Shanti Path | 26.890818, 75.8176907 | 2.7428 |
| Jaipur | [node 7698409990](https://www.openstreetmap.org/node/7698409990) | Ayurvedic Hospital | Krishna Puri, Jamuna Nagar, Sodala | 26.9092879, 75.7706864 | 4.8375 |
| Jaipur | [node 7694995659](https://www.openstreetmap.org/node/7694995659) | Aayurved Clinic | Shrinath Vihar, Baldeogarh | 26.8985199, 75.885527 | 6.8620 |
| Jaipur | [node 7698135327](https://www.openstreetmap.org/node/7698135327) | Anurag Ayurveda Clinic | Near Mansarovar Metro Station | 26.8779972, 75.7414491 | 8.7445 |
| Jaipur | [node 7695123049](https://www.openstreetmap.org/node/7695123049) | Bhagwati Ayurveda & Panchkarma Research Centre | Jagatpura | 26.8097423, 75.8672891 | 12.6942 |

These are OSM's spellings and address fragments, not corrected institutional
claims. All seven have state Rajasthan and blank `addr:city`; the app does not
invent a facility city. The search heading is the separately resolved MapTiler
location. IDs are unique within each response, distances are ascending and all
are within 20 km. Clinic names containing a person's name do not create or verify
a doctor profile. All results have `booking_enabled=false`, external provenance
and no VedAmrit verification claim.

The first OSM point is **24.588557, 73.6795457**. It is independent of internal
UDR-001's approved **24.588336, 73.679142**; those internal coordinates and DRAFT
identity remain unchanged. The external listing does not complete hospital
identity verification. The internal verified directory and doctor directory
still return zero records, including a search for Madan.

Directions URLs were checked against all seven returned coordinate pairs. Actual
card taps opened Google Maps for node 6734493685 and node 7698578011, using
`24.5885570,73.6795457` and `26.8908180,75.8176907`, respectively. These are genuine
result coordinates, not the earlier synthetic Maps fixture. No eligible licensed
photo was returned for these seven results: neutral placeholders are correct.
The live photograph-download path remains unverified for lack of an eligible
reference, not replaced with generated or stock photographs.

### NextGIS: current free-service findings

The [official 16 October 2026 Overpass announcement](https://nextgis.com/blog/nextgis-overpass-api-server/)
explicitly supports mobile/web applications and promotes keeping the service
free; it does not require a paid plan in its access instructions. It documents
standard Overpass QL with form-encoded POST, or GET. This supports NextGIS as a
currently advertised free, technically compatible option. The runtime checks
above validate its use here; they are **not an unlimited-service guarantee**.

- [Official account/signup portal](https://my.nextgis.com/): choose Create account.
- [Official account creation guide](https://docs.nextgis.com/docs_ngcom/source/create.html).
- [Official API/key instructions](https://docs.nextgis.com/docs_ngcom/source/services.html#overpass):
  Software and services → Overpass API → Create API key; use the generated
  personal endpoint. The account portal itself timed out during this audit;
  its current signed-in screens and account entitlements were not inspected.
- [Current NextGIS terms](https://nextgis.com/terms/), updated 22 May 2026:
  use a legitimate account, protect credentials, do not bypass restrictions with
  multiple accounts, retain attribution and respect limits. Limits may change;
  the service is provided as-is. The reviewed official Overpass pages publish no
  numeric request quota, billing-card requirement or Overpass-specific SLA.

The separate [Web GIS cloud pricing table](https://nextgis.com/pricing-base/)
lists paid features for hosted-data use in third-party applications. It is not
an Overpass-specific quota/entitlement statement; do not purchase a plan or infer
an Overpass billing requirement from that table. Confirm current account terms
and capacity with the provider before a large rollout. Validation used the
NextGIS endpoint loaded from local `backend/.env`; this task did not create an
account, log into the account portal, write the key or enable a paid plan. Its
path/key were not printed or copied into source/reports.

If the owner chooses NextGIS, store **the full generated HTTPS endpoint** locally:

```text
# backend/.env — use the actual owner-generated URL, never this placeholder.
HOSPITAL_DISCOVERY_OVERPASS_URL=<personal HTTPS Overpass interpreter endpoint>
```

Restart the discovery server after saving. The singular setting deliberately
pins one endpoint and takes precedence over the optional list. A key embedded in
its path is never included in diagnostics or reports. Do not paste the URL/key
into chat, source or issue reports. The same setting accepts an explicitly
authorized HTTPS self-hosted interpreter; this task does not provision one.

### Other permitted free options

[Private.coffee's own policy](https://overpass.private.coffee/) permits any project,
including commercial use, without registration. It requests fair use, meaningful
client identification/contact, no personal data and OSM attribution; POST is
preferred. It offers no reliability warranty. Its interpreter remained
unavailable from this environment.

The [OSM public-instance table](https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances)
lists VK Maps as available to any project without stated request limits. This is
the table's description, not an independently obtained service-specific SLA.
Its interpreter was also unavailable. These two reviewed anonymous endpoints are
the default configured pair. The formerly used FOSSGIS primary is no longer a
default: its current guidance describes overload and stricter application-use
expectations; selecting it explicitly requires observing its current policy.

[HeiGIT ohsome](https://docs.ohsome.org/ohsome-api/stable/migration_guide.html)
offers a free account-keyed v2 API, with different extraction contracts. Its v1
endpoint is scheduled to close on **30 November 2026**, so no new dependency on
anonymous v1 was introduced. It is not an Overpass URL replacement.
[Geofabrik's official India extract](https://download.geofabrik.de/asia/india.html)
is a permitted OSM bulk-data option for a maintained local spatial index, but
the current download is about 1.6 GB and requires ingestion, refresh and coverage
handling. No large download or unmaintained snapshot was silently substituted.
Neither paid APIs nor Google Maps scraping were used.

The Consult tab now opens Community Care with three feature cards: **Nearby
Hospitals**, **Browse Verified Doctors**, and **Appointments**. Find Hospitals
opens a separate city/location search and external-results list. The five bottom
destinations remain Home, Wellness, Consult, Shopping and Profile. The existing
doctor directory, credential gates and appointment screens remain in use.

There is no patient-facing embedded map, coordinate input, marker selection,
radius control, admin review text or booking action for external places. The old
native map component is retained for isolated regression tests, not rendered in
this finder. Navigation card artwork is decorative generated artwork, never a
photograph of a listed provider. Real result cards use the qualified Commons
reference described below or a neutral hospital icon.

## Provider flow and configuration

1. An explicit Search Hospitals tap resolves the entered city/location directly
   from Android using the existing dedicated MapTiler Android key. This uses an
   independent HTTPS client with User-Agent `VedAmrit-Android`, without JWTs,
   logging interceptors or redirects. The key remains in ignored
   `local.properties` as `mapTilerApiKey`, or `MAPTILER_ANDROID_API_KEY`; never
   copy it into documentation, source or server configuration. An Android API
   key is distributed with the APK; provider restrictions and quota limits are
   required rather than assuming the APK can conceal it.
2. Geocoding is limited to India, with autocomplete disabled and at most five
   candidates. Invalid, virtual and unrelated fuzzy matches are rejected; a
   matching city outranks a same-name village. Equally plausible distant places
   prompt for district/state. Only eight resolved locations are kept in process
   memory for ten minutes, with a one-second minimum between uncached lookups.
3. Android sends the resolved point internally to Django. Django queries
   OpenStreetMap through Overpass, independently validates the point and actual
   distance, normalizes the public results and optionally looks up explicitly
   associated Wikimedia Commons file metadata. No ORM model is used by the
   discovery service and no external place becomes a VedAmrit hospital.

[MapTiler geocoding documentation](https://docs.maptiler.com/cloud/api/geocoding/)
and [Cloud terms, sections 6.1 and 6.4](https://www.maptiler.com/terms/cloud/)
were reviewed on the date above. Direct end-user requests avoid introducing a
server proxy without the required agreement. Search results have separate export
terms from map imagery. MapTiler's free plan covers noncommercial use and research
and development of commercial products; this implementation is **not evidence
that unrestricted commercial production is free**. Confirm the applicable account
terms and quota before rollout. No Google Places API or billing integration is
used, and no Google API key is required.

Backend settings, with defaults:

```text
HOSPITAL_DISCOVERY_OVERPASS_URLS=https://overpass.private.coffee/api/interpreter,https://maps.mail.ru/osm/tools/overpass/api/interpreter
HOSPITAL_DISCOVERY_OVERPASS_URL=<optional single-endpoint override; empty by default>
HOSPITAL_DISCOVERY_RADIUS_KM=20
HOSPITAL_DISCOVERY_DAILY_BUDGET=40
HOSPITAL_DISCOVERY_CACHE_DIR=<backend>/.cache/hospital-discovery
HOSPITAL_DISCOVERY_USER_AGENT=<descriptive VedAmrit identification and actual operator contact>
```

The radius is internal, configurable from 1 through 20 km, and absent from the
screen. Supply an actual operator contact in the User-Agent before deployment;
the development default identifies this bounded evaluation without inventing an
email address. Only explicitly configured endpoints participate in fallback;
there is no failover after rate limits/access denials and no host sharding.

## HTTP contract and data separation

```text
GET /api/care/discovery/hospitals/?location=<city>&latitude=<resolved-lat>&longitude=<resolved-lon>
```

Public, anonymous and throttled; an expired JWT does not prevent public search.
Location must contain letters and be 2–120 characters without control characters.
Coordinates must be finite and within the supported India bounding region
(latitude 6–38, longitude 68–98). Unknown/repeated parameters, including a caller
supplied radius, are rejected. The server does not assert that caller-provided
text is a verified address; the response's center is the query point and the app
displays the label returned by its own MapTiler request.

Successful response fields:

```text
location: {latitude, longitude}
provider: "openstreetmap_overpass"
count, results[], cached, truncated, fetched_at, attribution, notice
source_host, data_as_of: optional successful-provider provenance
results[]:
  provider: "openstreetmap"
  place_id: "osm:<node|way|relation>:<OSM ID>"
  name, city, state, address, latitude, longitude, distance_km
  source_url, coordinate_source
  listing_type: "EXTERNAL_PUBLIC"
  booking_enabled: false
  photo: null | {url, author, license, license_url, source_url, reference}
```

No private profile, patient identifiers, doctor credentials, phone number or
VedAmrit verification claim is included. Missing OSM address/city/state fields
remain missing; the searched city is not invented as a facility address. Android
also rejects non-OSM IDs, bookable/internal listings and invalid points. Results
are deduplicated by provider ID and ordered by distance. Distinct OSM objects may
still describe the same real campus; proximity alone is not grounds to merge them.

The query requires healthcare/amenity hospital, clinic, doctor or relevant
alternative healthcare tagging **and** an Ayurveda name or specialty indicator.
English `ayurved` and Hindi `आयुर्वेद` names are considered. General hospitals,
pharmacies/shops, abandoned/disused places and points outside the search distance
are excluded. Node coordinates or OSM geometry centers are identified in the
response. They are community-supplied positions, not approved patient entrances.

Existing `/api/care/hospitals/`, `/api/care/hospitals/nearby/`, doctor and `/api/booking/` contracts
remain separate and retain their eligibility rules. The 12 imported Udaipur
records are not the external discovery source. No hospital/doctor verification,
appointment, booking flag, permission, candidate or audit change is performed.

## Resource limits, failures and coverage

The Overpass query has an 8-second server runtime and 32 MiB server-memory limit;
the client uses 3-second connect and 25-second read timeouts and accepts at most 4 MB per response. It
requests at most 200 tagged objects, returns at most 60 valid places and flags
truncation. There are at most two physical attempts to distinct configured hosts
per search, separated by two seconds. HTTP 406/429 pause all provider access;
longer Retry-After responses also defer rather than switch providers. Query errors,
authentication/access denials and invalid configuration do not trigger fallback.
Partial results/timeouts are errors, never an invented empty successful search.

Transient failure opens a persistent endpoint circuit for 5 minutes, escalating
to 10, 20 and at most 30 minutes after repeated failures. Successful queries close
the circuit; an expired circuit permits a bounded next request under the existing
global lock. There are no per-search network health probes. If all circuits are
open, the endpoint fails promptly without further network traffic. Logs contain
only hostname, error category, HTTP status and elapsed time, never endpoint paths,
raw bodies, exception text, keys or patient data. Android's discovery-only read
timeout is 80 seconds to accommodate bounded failover and optional image metadata;
other Retrofit timeouts and authenticated flows are unchanged.

Successful OSM results are cached for six hours, failed queries for one minute.
Only public OSM data and the query point are cached; no raw MapTiler response or
private patient data is stored there. An ignored disk lock and daily ledger
coordinate workers on one host: one active provider search, a two-second minimum
attempt interval and a hard maximum of 40 physical Overpass attempts per UTC day,
including failures. A separate DRF throttle permits six requests/minute/IP.
For multiple hosts use shared coordination; the current disk lock is not a
distributed rate limiter. Configure cache retention/cleanup and monitor quota and
provider errors before broader deployment.

[Overpass operator guidance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html)
explicitly cautions against relying on public instances as a general application
backend. The conservative budget supports a bounded development evaluation, not
an unlimited production service or availability guarantee. A deployment needs an
operator-approved sustainable arrangement or a maintained instance. Optional
alternative operators require their own policy review; none is silently rotated
in to evade limits. OSM coverage and Ayurveda tagging may be incomplete or stale;
an empty result is not proof that no local hospital exists.

The UI distinguishes input/not-found/ambiguous location, offline, configuration,
rate-limit and backend failure states, with retry where applicable. Clear cancels
the request and discards stale results. A successful empty response explains OSM
coverage limitations. Provider error bodies, keys and stack traces are not shown.

## Local images and compact cards - Task 4.2G Stage A

The seven actual OSM mappings and expected filenames are in
[hospital-photo-mapping.md](hospital-photo-mapping.md). Local folders and the
draft manifest are under `backend/hospital_images/`; see the detailed
[supply/review instructions](../backend/hospital_images/README.md).

**No authentic photos were supplied or approved. Stage A retains placeholders.**
The example's seven entries are DRAFT, there is no active manifest created by this
task, and `HOSPITAL_LOCAL_PHOTOS_ENABLED=false` by default. Stage B requires actual
photos, documented rights, human identity/rights review and an explicit enable
flag. No photo was searched for, downloaded, generated or substituted here.

The current Android cards load only approved local-photo metadata from the same
configured discovery backend origin. The legacy `photo`/Commons field and its
backend normalization remain compatible for older API consumers, but this screen
does not use remote photos as a fallback. Missing/unapproved local images remain
the hospital icon. Isolated tests use colored bitmap fixtures, not photographs
of real facilities and never files in the production photo folders.

Discovery now adds `local_photo: null`, or approved metadata with exact OSM
type/ID, approval status, delivery digest, relative URL, public credit and license
information. No filesystem paths, consent documents, reviewer details or private
provider URLs are returned. Local approval is added **after** the six-hour OSM
cache lookup, so revocation is not hidden by cached discovery results.

```text
GET/HEAD /api/care/discovery/hospital-images/<type>/<id>/<sha256>/
```

This controlled endpoint requires the enable flag, a valid active manifest,
matching original file checksum and human-approved identity, documented rights,
and actual bounded JPEG/PNG/WebP content. No upload, arbitrary filename parameter,
URL proxy or directory listing is provided. GET/HEAD and conditional ETags
revalidate approval before bytes or 304; invalid/revoked images return 404. Delivery
uses explicit MIME, `nosniff`, `max-age=0, must-revalidate`, and a bounded sanitized
image cache. Original files are preserved; delivery removes EXIF/GPS metadata.
This is photograph review, not hospital/doctor verification or booking activation.

Run `python backend/manage.py validate_hospital_photos --example` to inspect the
drafts; the normal command checks `manifest.json`. `--strict` fails until all
entries are approved and valid. The command never approves, edits records or
applies migrations. It provides original-file checksums for an actual human
decision. Production serving requires the configured HTTPS discovery backend.

Cards now use a rounded proportional thumbnail beside a wrapping prominent name,
followed by address and a compact distance/source/Directions row. Credits and a
license link are displayed for supplied approved images. Coil handles loading
and failure with the same-sized placeholder; local-image memory caching is
disabled and normal disk/HTTP revalidation is used. Cards are spaced by 10 dp,
use 12 dp inner padding and retain a minimum 48 dp Directions target. The finder
has 144 dp bottom scroll padding. The three landing cards, MapTiler geocoding,
NextGIS query, verified doctor screens and appointment flows were not redesigned.

OSM results display linked **© OpenStreetMap contributors · ODbL** attribution;
see [OSM copyright and licence](https://www.openstreetmap.org/copyright).
The finder also credits MapTiler for location search.

Directions uses the selected row's finite real OSM coordinate pair in Android
`ACTION_VIEW`, preferring `com.google.android.apps.maps`, then a generic browser/
maps handler. No origin/GPS permission is required, and VedAmrit does not start
navigation automatically. If no handler exists, the screen explains the failure.
[Google Maps URLs](https://developers.google.com/maps/documentation/urls/get-started)
require no API key. There is no paid routing API or directions backend.

### Task 4.2G Stage A results

| Check | Result |
| --- | --- |
| Django regression | **312 run: 302 passed, 10 expected skips**; includes 19 local-photo tests |
| Android unit tests | **222 passed**, zero failures/errors/skips |
| OnePlus regression | **29 passed** in one run: 11 finder/landing, 5 doctor, 11 appointment, 2 live-city cases |
| Focused live phone check | **2 passed** with real listings, placeholders, bottom-nav clearance and actual Maps launches |
| Real discovery | HTTP 200: Udaipur 2, Jaipur 5; all seven `local_photo` values null |
| Draft-manifest validation | 7 DRAFT entries, 0 approved; missing files/rights correctly reported |
| Debug APK/test APK | Built and installed with app data retained |
| Schema dry run | No changes detected; no live migrations applied |
| Lint | Existing 3 errors, 108 warnings, 1 hint; no new findings |

The local-image positive tests use temporary Pillow or MockWebServer geometric
bitmaps. They verify codecs, approval gates, rights, ID/file-hash invalidation,
path rejection, conditional-serving security, Coil rendering and failure/layout
states. **They are not proof of authentic hospital photo rendering.** The latter
is explicitly pending Stage B after at least one real approved photo is supplied.

Device layout coverage includes a 320 x 640 dp fixture with a long name and the
bottom bar. The real OnePlus searches scroll every result's name/address/button
into view; the last card's Directions button is above the bottom navigation in
both cities. Actual Maps launches use OSM node 6734493685 and node 7698578011.

The ten Django skips remain seven isolated-PostgreSQL race tests and three
opt-in real RAG/agent/PDF checks; no SQLite concurrency claim is made. The existing
lint errors remain `PublicPdfDownloads.kt:55`, `themes.xml:8`, and
`PatientProfileScreen.kt:955` and were not changed or suppressed.

Full current evidence and preservation comparison:
[Task 4.2G validation](import-reports/hospital-photos-4-2g-validation.json).
Raw local logs/screenshots use the `build/hospital-photos-4-2g-*` prefix.

Stage A's final read-only snapshot matched all ten protected directory/doctor/
permission digests, UDR-001, booking flags and migration history. One metadata
exception prevents claiming all private data was unchanged: table
`agentic_reports_patientprofile` count remained **2**, while its maximum
`updated_at` advanced from **05:09:11.520517 UTC** to **05:58:04.924670 UTC** on
28 October 2026. Other tracked private counts/timestamps matched. The cause and
writer were not established from the nine available request logs. Private field
values were not inspected, and the record was not edited/reverted. The photo
preview uses a dummy database backend; tests use isolated SQLite, and the new
photo services contain no ORM writes. That does not identify the timestamp's
writer or justify a blanket preservation claim.

## Task 4.2F validation and runtime setup

| Check | Final result |
| --- | --- |
| Targeted Django regression | **104 passed**, zero failures/skips: discovery, public directory, doctor verification/visibility and booking |
| Discovery subset | 28 cases included above, including circuits/fallback, 406/429/access denials, query remarks, malformed data and redaction |
| Android unit tests | **216 passed**, zero failures/errors/skips |
| OnePlus CPH2619 / API 35 | **27 unique cases passed across runs**, including two strict genuine-result/Directions cases |
| APK build/install | Debug and test APKs built and installed with `adb install -r`; app data retained |
| Installed APK comparison | Pulled installed `base.apk` matches built APK SHA-256 |
| Migration dry run | **No changes detected**; no live migrations applied |
| Latest lint run | Existing **3 errors, 108 warnings, 1 hint**; no new discovery production findings |

The phone completed 9 Community Care cases, 5 doctor cases and 11 appointment
cases before an ADB disconnect interrupted the initial run. Those 25 completed
cases comprise 23 isolated fixture tests and two anonymous live security/empty
checks. USB forwarding was restored, then both city tests passed in focused runs.
The final strict run required nonempty genuine results, scrolled every returned
name/address/Directions button into view (all seven rows), and opened Maps from
the selected first card in each city. This is not claimed as one uninterrupted
27-case run. Earlier live failure-state checks also passed before the query fix;
they are not counted as genuine-result success.

MockWebServer fixtures cover loading, successful listing/photo display, image
failure/placeholder, empty, offline, backend errors/retry, clear/stale requests,
small-width layout, Directions fallback/no handler and existing doctor/booking
behavior. Positive credential/booking fixtures remain isolated and never entered
PostgreSQL. The updated live test's `requireLiveHospitalResults=true` flag fails
on either service errors or a successful empty result, preventing an error-screen
pass from being presented as successful live discovery.

| Outcome category | Evidence |
| --- | --- |
| Verified live discovery | Udaipur 2 and Jaipur 5 real OSM listings returned by NextGIS through Django; all seven displayed on OnePlus |
| Synthetic fixtures | Explicitly isolated MockWebServer and Django fixtures; not the source of the live seven rows |
| Service unavailable | Earlier anonymous interpreter timeouts/502 and original NextGIS query-timeout error; correctly returned as errors, not empty coverage |
| No matching hospitals | Supported and fixture-tested as successful HTTP 200 with empty results; **not observed in the successful live Udaipur/Jaipur searches** |

No PostgreSQL concurrency, real booking transaction or full RAG/agent/PDF run was
needed for this discovery-only change. The targeted Django runs use isolated
in-memory SQLite; they are not PostgreSQL concurrency evidence. The earlier
redesign's broader results remain preserved in
[the original validation report](import-reports/nearby-hospital-finder-validation.json).

### Live-data preservation

Before/after PostgreSQL audits used `REPEATABLE READ, READ ONLY`. All **10 protected
directory/doctor/permission model digests** matched. Tracked patient/agentic and
consultation counts and maximum timestamps matched; private row contents were
not compared. This does not prove every private field or the entire database was
unchanged. Migration history matched.

UDR-001 remains **DRAFT**, revision **3**, location **APPROVED**, candidate **61**,
coordinates **24.588336, 73.679142**, booking **false**. There are **zero** hospitals
with booking enabled. Anonymous live `/api/care/hospitals/`, search for Madan and
`/api/care/doctors/` all returned HTTP 200, count 0. The similarly named external
OSM listing neither publishes the internal record nor creates a verified doctor.

### Remaining limitations and rollout work

The live discovery acceptance check is complete for these two searches. Public
provider availability, future quotas and OSM completeness remain outside the
application's control; this is not an uptime/SLA claim or independent clinical
verification. Other cities can legitimately return no matches. No eligible real
photo was returned, so the genuine photograph-download path is still unverified.

Deploy the endpoint to the intended HTTPS backend before release, retain the
server-only NextGIS configuration, confirm current provider capacity/terms and
MapTiler plan eligibility, and configure operator contact, cache retention and
multi-host quota coordination as appropriate. The current locally configured
single NextGIS URL pins that endpoint; no anonymous fallback is used while that
single override is set. Never rotate accounts/endpoints to bypass access denials
or quotas. Human hospital/doctor verification remains a separate workflow and
appointment booking remains disabled for all live hospitals.

The existing lint errors are `PublicPdfDownloads.kt:55` (API 29 downloads API),
`themes.xml:8` (API 29 attribute) and `PatientProfileScreen.kt:955` (ViewModel
construction in a composable). They were not changed or suppressed here. The
warning count differs from the earlier run; no claim is made that this task fixed
unrelated warnings.

Task 4.2F built/installed debug APK SHA-256 (superseded by the Stage A build):
`b3d54d055ded5a0a4d705ede6b69375f5661d8c5ce4bc57f39803a4c5fa6cc79`.

Evidence:

- [Task 4.2F sanitized validation report](import-reports/nearby-hospital-finder-4-2f-validation.json)
- APK: `app/build/outputs/apk/debug/app-debug.apk`
- Genuine phone screenshots/outcomes: `build/hospital-discovery-4-2f-evidence/`
- Genuine HTTP responses: `build/hospital-discovery-4-2f-http-results.json`
- Query timeout diagnosis: `build/hospital-discovery-4-2f-query-diagnosis.json`
- Optimized query probe: `build/hospital-discovery-4-2f-optimized-jaipur.json`
- Django tests: `build/hospital-discovery-4-2f-regression-final.txt`
- Android build: `build/hospital-discovery-4-2f-android-build.txt`
- Phone regressions before disconnect: `build/hospital-discovery-4-2f-device-tests.txt`
- Strict real-result/all-row/Directions tests: `build/hospital-discovery-4-2f-all-results-device-tests.txt`
- Lint: `build/hospital-discovery-4-2f-lint.txt`

The debug APK uses the existing backend on `http://127.0.0.1:8000/` for all existing
features and a **separate discovery-only preview on port 8011**. That preview uses
Django's dummy database backend and exposes only discovery plus a health endpoint;
database access is disabled, not merely pointed at a different database. It cannot
read/write patient or directory records. Production needs this endpoint deployed
on the real HTTPS backend; no database migration is needed for discovery.

```powershell
# Project root; dedicated Android MapTiler key already configured locally.
.\build\readiness-venv\Scripts\python.exe scripts/run_hospital_finder_preview.py
# In another shell, with the phone connected and unlocked:
.\gradlew.bat --offline '-PagenticApiBaseUrl=http://127.0.0.1:8000/' '-PhospitalDiscoveryApiBaseUrl=http://127.0.0.1:8011/' :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest
adb -s 6dea27cd reverse tcp:8000 tcp:8000
adb -s 6dea27cd reverse tcp:8011 tcp:8011
adb -s 6dea27cd install -r app/build/outputs/apk/debug/app-debug.apk
```

The preview interpreter is the existing Task 4.5 dependency candidate environment;
its `.pth` fallback to prior ML packages means it is not a clean reproducible
dependency installation. Do not use this development server or environment as a
production deployment. USB forwarding is debug-only and must be re-established
after reconnecting the phone. The normal stored LAN configuration was not edited.

No PostgreSQL reset, live migration, live business write, commit or push was made.
