# Upload connection recovery — 1 November 2026

Scope: **upload connectivity only**, following the owner's explicit reply. Voice configuration, Android APKs, existing app sessions, databases/storage and all running application services were left unchanged. No dependency was installed and no migration/reset was performed.

## Cause and repair

The OnePlus remained on the isolated document demo (`com.vedamrit.medicaluploadtest`), whose API origin is `http://127.0.0.1:8766/`. USB reconnection had removed its `adb reverse` rule. Django, the PostgreSQL demo cluster, OCR and the worker were still running; restarting them was unnecessary.

Restored only:

```powershell
& 'C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe' -s 6dea27cd reverse tcp:8766 tcp:8766
```

Added a bounded recovery watcher. It restores a missing rule only after verifying the original loopback Django listener, command line, PID and process creation time. It refuses conflicting rules/replacement processes and does not forward OCR, voice or database ports. It reads no patient data or credentials and performs no app actions.

Current watcher: PID **31780**, started about **06:08 IST**, with a **90-minute** limit. Its status/control directory is `D:\VedAmrit\build\vedocr-connection-repair-4df6fe334c64`. The existing demo server's original four-hour deadline remains approximately **07:33 IST**; this watcher does not extend or restart it.

Startup command used, launched hidden through `Start-Process`:

```powershell
.\backend\.venv\Scripts\python.exe -B scripts\watch_document_demo_reverse.py --runtime-json D:\VedAmrit\build\vedocr-hackathon-936bd9849561\current-runtime.json --control-root D:\VedAmrit\build\vedocr-connection-repair-4df6fe334c64 --backend-pid 12368 --serial 6dea27cd --minutes 90
```

Creating `stop-watcher.flag` inside that control directory stops only the watcher. The watcher never stops Django/PostgreSQL/OCR or changes their storage.

## Executed verification

- Restored phone-to-Django access: unauthenticated document request returned the expected **HTTP 401**, demonstrating connectivity while retaining JWT enforcement.
- Registered a new synthetic connectivity-test account in the already-approved disposable demo database. Its JWT stayed in memory and was not stored in Android's token store or command arguments.
- Sent an actual synthetic PNG multipart request **from the OnePlus through the repaired USB connection**: **HTTP 202**.
- Polled that account's document from the phone: reached **`completed_with_warnings`**, with genuine extracted synthetic text and `verified=false`.
- Queried server history from the phone: the same document was present, **HTTP 200**.
- **11 route-watcher tests passed**, zero failures, process exit 0: five new document-route tests plus six existing voice-route watcher regressions. Tests cover original-process ownership, conflicting mappings, unauthorized devices, disallowed service ports and the existing default watcher behavior. Command:

```powershell
# Working directory: D:\VedAmrit\scripts
..\backend\.venv\Scripts\python.exe -B -m unittest test_document_demo_reverse test_voice_reverse_watcher -v
```

The phone verification used shell HTTP with binary-safe transport, not a repeated full Compose UI test. Initial raw-stdin diagnostic attempts received no response; another diagnostic parser failed on ADB newline conversion. They are not counted as passes. The final complete upload → OCR → history check succeeded. The new synthetic account is separate from the presenter's existing accounts/documents; the presenter's app session was not changed.

Evidence: `build/vedocr-connection-repair-4df6fe334c64/phone-upload-verification.json`, `watcher-tests-final.log`, `watcher.log`, `watcher-status.json` and `watcher-error.log`.

## Phone reconnection and pending upload

Immediately after the successful check, ADB lost the OnePlus again: `adb devices` showed no connected device and the watcher recorded `device_unavailable`. Keep the phone connected with a data-capable USB cable and unlock it. The watcher will restore the rule automatically when that device reconnects to the same running backend. Physical reconnection was requested from the owner.

For the existing interrupted upload, tap **Check upload status** first. If no server receipt exists, use **Recover or retry same upload** to preserve the original upload key. Do not select/upload a second copy merely because a response was interrupted.

Voice was independently confirmed as **HTTP 503 `voice_disabled`** in this document-only sandbox, with no voice service listening. The owner chose upload-only recovery; no voice service/configuration was started or changed.

## Exact source/report changes

Added only:

1. `scripts/watch_document_demo_reverse.py`
2. `scripts/test_document_demo_reverse.py`
3. `docs/VEDOCR_UPLOAD_CONNECTION_RECOVERY.md`

Existing watcher files, the hackathon readiness report, Android/backend/OCR/voice source, environment files and installed applications remain untouched. Generated recovery evidence is confined to the ignored `build/vedocr-connection-repair-4df6fe334c64` directory.
