# Local Android connection and session-timeout fix

Validated 30 October 2026 on the connected OnePlus. This is a local development connectivity correction, not another voice-integration phase.

## Cause

The installed APK still used `http://172.16.106.25:8000/`, while the computer's Wi-Fi address had changed to `10.61.21.174`. A direct request from the phone to the old address timed out. The current address reached the existing normal Django server, but that server's existing `ALLOWED_HOSTS` expected the original host.

The earlier USB reconnection restored forwarding for phone localhost only. It could not fix an APK sending requests to the old LAN address. The separately owned Phase 8 test server was also still listening on computer loopback; switching the app blindly to localhost would reach that different test runtime.

## Fix

Added an optional **debug-only connection-host override**. Current local configuration:

```properties
agenticApiBaseUrl=http\://172.16.106.25\:8000/
agenticApiConnectHost=10.61.21.174
```

Retrofit's canonical base URL remains unchanged, preserving origin/user-based patient partitions and existing JWT storage. The interceptor connects to the explicitly configured current private IP while retaining the original HTTP Host accepted by the same Django backend. It applies only to that configured API base, including login and token refresh. Other origins are not rewritten. HTTPS/public targets are rejected by the routing helper. Release builds contain an empty override and the client requires `BuildConfig.DEBUG` before enabling it.

The override must point to the **same trusted backend/database**, not another server with a different patient namespace. No JWT validation, patient ownership, scoring, database, clinical records, allowed-host configuration or firewall rules were changed.

## Files

- `app/build.gradle.kts`: optional `agenticApiConnectHost` property and debug/release BuildConfig values.
- `app/src/main/java/com/example/vedaahar/network/DebugApiConnectionInterceptor.kt`: private development routing while preserving canonical API identity.
- `app/src/main/java/com/example/vedaahar/network/ApiClient.kt`: use the override for the configured debug API's unauthenticated/authenticated clients.
- `app/src/test/java/com/example/vedaahar/network/DebugApiConnectionTest.kt`: socket routing, original Host/path/JWT/patient identity, unrelated origins and invalid/public/HTTPS target rejection.
- `local.properties`: local connection IP only; existing canonical API URL retained.

## Actual validation

- Android debug build succeeded, offline Gradle; **278 JVM tests passed**, no failures/errors/skips.
- Verified the installed and new APK signing certificates match.
- Updated the installed main app with `adb install -r`; no uninstall or app-data clear.
- All **10 checked authentication/assessment preference files** were byte-identical immediately after the update, before launching the app.
- After launch and normal session restoration, all **9 checked clinical preference files** still matched their prior hashes. JWT access data can legitimately refresh after launch.
- Observed the real VedAmrit **Home** screen with no Login screen or visible timeout/session error after startup. No patient credentials were extracted or printed, and no assessment answers were entered.

Evidence: `output/session-connectivity/android-tests.txt`, `test-summary.json`, `upgrade-check.json` and `phone-check.json`. Device preference inspection retained hashes only, not patient content.

## Future local IP changes

If the computer's LAN address changes again, update only `agenticApiConnectHost` to its current reachable private IPv4 address and rebuild the debug app. Keep the canonical API identity unchanged when continuing against the same backend. Use the existing signing key and an in-place install to retain data. This override requires phone-to-computer LAN/hotspot connectivity; it does not turn a LAN connection into USB forwarding.

Remove the property to use normal direct routing. Do not use this override to merge different databases or bypass authorization. No Python voice-service implementation or protected backup directory was touched.
