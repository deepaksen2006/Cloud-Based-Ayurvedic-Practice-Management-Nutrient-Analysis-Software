# Local hospital photographs - Task 4.2G

**Stage B, 28 October 2026:** two supplied Udaipur JPEGs have been inspected and
their filenames corrected. The ignored active `manifest.json` has been prepared,
but **all seven entries remain DRAFT**. Rights/source information is missing;
the dispensary photograph has an unresolved clinic association and insufficient
width. No photograph is approved. `HOSPITAL_LOCAL_PHOTOS_ENABLED` remains false
and public/release placeholders remain active. The separate local debug preview
below does not confer approval. See the mapping document for candidate checksums,
identity findings and the exact information still needed from the owner.
Do not copy stock/generated images here or create empty JPG files.

## Local Android debug preview (separate from approval)

At the owner's request, the two existing Udaipur candidates can be bundled in an
**opt-in debug build only** using `-PlocalHospitalPhotoPreview=true`. Gradle copies
only `node_6734493685.jpg` and `node_7686699318.jpg` into generated debug assets;
the original files are untouched. No image is served by Django for this preview.
Debug mapping uses exact canonical OSM node IDs, never facility names. It only
decorates matching real external search results; it creates no hospital records.

The first caption is **Debug photo preview**. The second is **Unverified photo**:
its facility identity and rights remain unconfirmed, and its low-resolution bytes
remain unchanged. Original-size decoding and `ContentScale.Inside` prevent
enlargement. This is not a way to pass the public image validator.

The property defaults to false. The release implementation always returns no
candidate, even if this Gradle property is supplied; release assets exclude the
candidate directory. The normal approved-photo endpoint and all manifest
attestations are unchanged. Keep the public photo flag false until real approval.

Build from the project root with the existing USB discovery preview running:

```powershell
.\gradlew.bat --offline '-PagenticApiBaseUrl=http://127.0.0.1:8000/' '-PhospitalDiscoveryApiBaseUrl=http://127.0.0.1:8011/' '-PlocalHospitalPhotoPreview=true' :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest
```

The original rights/identity requirements below still apply to any public or
release use. Previewing a candidate does not approve it or enable booking.

The [mapping table](../../docs/hospital-photo-mapping.md) was generated from the
existing live discovery API, not screenshot-name matching. These are independent
external OSM places; approving a photograph never verifies a hospital or doctor,
publishes internal UDR-001 or enables booking.

## Expected files

```text
backend/hospital_images/
  udaipur/node_6734493685.jpg
  udaipur/node_7686699318.jpg
  jaipur/node_7694995659.jpg
  jaipur/node_7698135327.jpg
  jaipur/node_7698578011.jpg
  jaipur/node_7698409990.jpg
  jaipur/node_7695123049.jpg
  manifest.example.json
  README.md
```

Only the two Udaipur files currently exist; Jaipur entries are expected
destinations, not existing photographs. PNG and single-frame WebP
are also supported; change the extension in `relative_file` to match the genuine
file content. Do not change its OSM type/ID basename. Photos, the active
`manifest.json` and any `permissions/` documents are ignored by Git.

## Stage B: supply, review, then enable

1. Supply your authentic facility photos and rights details. Check each OSM link
   in the mapping document against the facility depicted. Use **type + ID** for
   assignment; names are human review labels only. `node:123` and `way:123` are
   different places. Do not change hospital database records to match a photo.
2. An active DRAFT manifest is now prepared; do not overwrite completed review
   information. For a new installation, copy `manifest.example.json` to
   `manifest.json`. Keep all entries DRAFT while
   completing them. Do not copy this file to Django's general media directory.
3. For each actual file fill `source_photographer`, `copyright_owner`,
   `attribution_text` and the usage-rights fields below. The facility name is only
   for human review; it never replaces the OSM name in discovery.
4. Validate files using the existing local backend interpreter from the project
   root (substitute your installed backend venv if needed):

   ```powershell
   .\build\readiness-venv\Scripts\python.exe backend/manage.py validate_hospital_photos
   ```

   This prints only OSM identifiers, safe validation codes, dimensions and a
   `candidate_file_sha256`. It does not approve/edit the manifest or query/write
   patient/hospital records. Pending entries are reported without failing the
   command; `--strict` requires every entry to be approved and valid.
5. A human reviewer must actually confirm the pictured facility and documented
   rights. Record their real `reviewed_by`, an ISO-8601 `reviewed_at` with timezone,
   `identity_confirmed: true`, `rights_confirmed: true`, `approved_osm_identity`
   matching that entry's canonical `osm:<type>:<id>`, and the inspected original
   file's exact `approved_file_sha256`, and finally `status: "APPROVED"`. Never
   fill these fields as unearned attestations. Photograph approval is independent
   of clinical identity/credential verification.
6. Run the command with `--strict`. If only some photos are ready, keep the others
   DRAFT: the normal command reports them and only individually valid approved
   entries can be displayed. A full strict check will fail until all are ready.
7. Only after that review, explicitly set the following in ignored `backend/.env`
   and restart the discovery backend:

   ```text
   HOSPITAL_LOCAL_PHOTOS_ENABLED=true
   ```

8. Refresh Udaipur/Jaipur search on OnePlus. Verify actual photo, facility match,
   credit/license, fallback/error handling and Directions. **Actual photograph
   rendering remains untested until you supply at least one approved photo.**

To inspect the Stage A template without creating an active manifest:

```powershell
.\build\readiness-venv\Scripts\python.exe backend/manage.py validate_hospital_photos --example
```

## Rights fields

- `rights_basis: "LICENSE"`: supported names/URLs are CC BY 3.0/4.0, CC BY-SA
  3.0/4.0, CC0 1.0, or Public domain. Use the matching HTTPS Creative Commons
  license/public-domain URL. Noncommercial/no-derivatives licenses are not
  accepted by this delivery path. Keep evidence that this photograph was actually
  offered under that license; a typed license name is not independent proof.
- `rights_basis: "PERMISSION"`: document explicit app/public-display permission
  in `permission_reference` (at least ten characters), retain the consent locally,
  and give `license_name` a meaningful label such as `Used with permission`.
  `license_url` may be blank, or a safe public HTTPS rights page. Do not put a
  private consent-file path in a public license URL.
- `attribution_text` is the exact public credit. Include author/copyright owner
  and any credit required by the license or permission. Reviewer identity,
  consent reference, source details and filesystem paths are not public fields.

## Validation and delivery

Files must decode as single-frame JPEG, PNG or WebP, match their extension, be
at most **8 MiB**, have width **320-6000**, height **180-6000**, and at most
**16 million pixels**. Real file content is decoded; renaming a non-image is not
sufficient. Missing files, animation, invalid rights/review, duplicate OSM mapping,
unsafe paths, symlinks/junctions and mismatched approval checksums fail closed.

The approved original checksum binds review to the exact bytes. Replacing a file
requires a new human review/checksum; it does not inherit the prior approval.
Originals are never edited. Delivery re-encodes the same image, applies its EXIF
orientation and strips EXIF/GPS/other non-image metadata. This produces a separate
content digest for the public URL and bounded in-memory cache. Permission must
allow app delivery/resizing; original license/permission and attribution still
apply.

Discovery adds optional `local_photo` metadata after its OSM cache lookup, so a
six-hour provider cache never preserves a revoked local approval. Its relative
URL uses only OSM type/ID and the delivery digest:

```text
/api/care/discovery/hospital-images/<type>/<id>/<sha256>/
```

There is no arbitrary filename, directory listing, upload or remote-photo proxy.
The endpoint checks the enable flag, manifest, exact file hash and rights/review
again before bytes **or a 304 response**. It serves explicit image MIME,
`nosniff`, ETag and `max-age=0, must-revalidate`. Android disables memory caching
for these images and uses normal Coil disk/HTTP cache revalidation. An already
displayed image cannot be recalled instantly; revocation is observed on the next
search/image revalidation. Refresh after any approval change.

Local debug delivery uses the existing discovery origin, normally
`http://127.0.0.1:8011/` with `adb reverse tcp:8011 tcp:8011`. The NextGIS endpoint
and its key are never sent to Android. Production must provide this controlled
route over the configured **HTTPS** discovery backend; no blanket exposure of
`hospital_images/` through static/media is configured here.
