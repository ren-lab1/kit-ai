# Kit AI RC3 — remediation and release gates

Private source candidate based on the exact RC2 archive SHA-256 `e39927b3ed8a75f354e6ff857891e8154398881da4f683ccda15a5731287b2b1`. The independent RC2 audit of 9 December 2026 is the acceptance basis. No live Core, real account, production SSH or provider was contacted. RC1, RC2 and the owner installation were not modified. Scope: source work, offline component testing on Linux, and a source-only demo installer prototype.

Status terminology: **Component** means the named client mechanism is implemented and tested where stated; it is not Windows E2E proof. **Partial** means an important part of the original requirement remains. **External** means this cannot be closed from this client source and current Linux environment.

## RC2 new findings

| ID | Status | RC3 evidence / residual gate |
|---|---|---|
| N01 | Component | `profile_paths.py`, participant/demo launch and `test_n01_rc3_history_never_enters_legacy_path` isolate mutable RC3 data from old history while retaining existing identity and profile lock. No automatic migration. Existing legacy RC1/RC2 shared DB remains unsafe for RC1 rollback; documented in START_RU. |
| N02 | Component | `enrollment.py` checks local receipt version before resume and requires matching account/status `terms_version`; missing/different status version fails closed. Distinguishes local re-consent from stale configuration. Four synthetic activation tests. Real contract and server-side consent enforcement pending. |
| N03 | Partial | `lifecycle.py`, Kit shutdown, tray gating, corrector cancellation, SSH background cleanup, local I/O and image workers are accounted for. Corrector HTTP can cancel, pending paste restoration is awaited. Voice model loading/recognition, Windows audio playback, native decoders and filesystem calls may still delay exit; no unsafe forced QThread termination. Actual Windows shutdown needs tests. |
| N04 | Partial | `ssh_tunnel.py` separates TCP and Core probe events; probe in supervisor, cancellable 100 ms readiness wait, stop cleanup outside Qt event loop. Current legacy GET / -> 501 compatibility probe remains, not authenticated health. Need agreed Core health endpoint and native SSH verification. |
| N05 | Component | `preferences.py` normalizes all supported settings including null/out-of-range threshold and invalid types; valid microphone description retained; atomic settings writes in `local_io.py`. Unit tests, native Qt settings acceptance pending. |
| N06 | Component | `kit_device_access.py` validates receipt after DPAPI and before save; `enrollment.validate_receipt` schema, types and values. Malformed synthetic receipts rejected without deleting key/receipt. Actual Windows DPAPI/ACL pending. |
| N07 | Component (static) | Demo blocks `http`/`https` external link activation and Chrome action; no Core/Ollama branch. Native interaction and frozen demo pending. Explicit local file export is still available. |
| N08 | External | Setting label/description now truthfully says client search commands. No claim Core tools disabled during ordinary chat; server contract and policy enforcement require separate authorized Core review. No protocol invented or VPS changed. |
| N09 | Component | `history_store.entries` read-only connection; read succeeds during external BEGIN IMMEDIATE and sees committed snapshot; exclusive-lock test remains bounded. Writers serialized and pairs atomic. Existing databases may still need migration at write; no automatic deletion. |
| N10 | Partial | Run command length checked; existing foreign startup entry untouched. Prototype demo installer uses stable per-user path, scoped shortcuts and uninstall. Release installer migration/registry ownership/update/uninstall not validated or complete. |

## Earlier RC1 audit matrix

| ID | Status | RC3 change / remaining work |
|---|---|---|
| B01 | External | Project/asset/model/provider rights and LICENSE/NOTICE cannot be assigned without owner clearance. Do not redistribute. |
| B02 | Partial | Standalone demo source path, isolated profile, minimal setup and frozen demo build recipe. Native clean setup/frozen build not executed. Real AI still requires approved Core/config/terms/models. |
| B03 | External | Windows E2E and controlled Core test pending. See acceptance checklist. |
| H01 | Component | RC2 context provenance regression tests retained; RC3 separate history path. Only explicit chat pairs reused, local vision/document/search not reused automatically. Server retention outside scope. |
| H02 | Component/Windows pending | Startup history in QThread including demo, read-only normal reads, serialized transactional writes, bounded SQLite contention. GUI cached answer even when write fails. Native I/O scheduling not measured. |
| H03 | Partial | Clipboard ownership/revision checks on focus change and cancellation, manual copy result through tray/context menu as a fallback. Automatic Ctrl+V consumption cannot be universally acknowledged; 750 ms best-effort restore remains. Verify rich formats and concurrent copy in native apps. |
| H04 | Partial | Cancellable HTTP wait through Core, one overall remote request budget including document parse, local Ollama transport with shared deadline and no redirects/proxies, cancellable OCR subprocess wait, timed isolated document parse, async SSH cleanup. Already accepted inference cannot be revoked by client disconnect. Voice, playback and native OS calls can still delay full shutdown. |
| M01 | Component/Windows pending | Existing animation deleteLater lifecycle fixes retained, installer fade has controlled previous animation. Native object count/RSS pending. |
| M02 | Partial | Image decode/scale and PNG encoding off GUI, settings/export off GUI, static theme chevrons, history rendering split into scheduled ~6 ms batches, very large messages plain preview with explicit full-text/code export viewer. Full rebuild still occurs on major history updates; native layout, screen capture, clipboard and explicit large viewer may cost frames. No claim of 60 FPS. |
| M03 | Partial/Windows pending | Office decompression and text limits, isolated timed subprocess, Linux RLIMIT_AS 512 MiB and source Windows Job Object process memory/one child/kill-on-close guard before parsing. Parser process is not an OS security sandbox. Windows Job/timeout/complex PDF stress tests required. |
| M04 | Component | Local-only loopback transport with no proxy/redirect, allowlisted API paths, remote metadata filter, cancellable reads; loopback tests including rejected redirect. Actual installed Ollama offline behavior pending. |
| M05 | Component | Search only sends approved query, no automatic history, expanded query displayed. Prior payload regression tests. Core/provider behavior pending N08. |
| M06 | Partial | One corrector/one playback, corrected text fallback, local HTTP cancellation and shutdown tracking. Native playback/Whisper computation not forcibly interrupted. |
| M07 | Partial | Explicit local history deletion via settings, separate version data, plaintext/retention documented. No automatic quota, auto-delete, encryption or server deletion. User owns retention decision. |
| M08 | Partial | Redacted SSH diagnostics, separate TCP/legacy Core readiness, reconnect and async stop. Dedicated authenticated Core health endpoint pending. |
| M09 | Partial | Removed unused direct dependencies sounddevice, psutil, ddgs, playwright after dead-path removal; setup reuses recorded local lock. Windows lock, verified CI and CVE/SAST checks outstanding. Ruff syntax/undefined-name gate added to CI but not executed here. |
| M10 | Component | Named RC3 regression, local transport and installer-backend tests in addition to retained RC2 tests; actual log in TEST_RESULTS_RC3.txt. Full native and Core tests pending. |
| M11 | Component | Nonfunctional deep-think switch remains hidden; restore only on supported server protocol. |
| L01 | Component | Removed unreachable local document/search branches, unused local public web transport, unused model profile selection and audio helper. Preserved followup expansion, Core search, vision/OCR and v14 engine. |
| L02 | Partial | New modules for enrollment, paths, preferences, lifecycle, local I/O, image loader, local transport, document isolation, history rendering and full-answer viewer. Global profile and large Qt controller still exist; no risky wholesale rewrite. |
| L03 | Partial | New modules organized with named responsibilities; conservative Ruff gate in CI. Full formatting/style cleanup, lint execution and static/security scanning pending. |
| L04 | Partial | Original 144 PNGs and v14 engine byte-preserved. Hidden/idle animation timer behavior retained. Whisper caching and frame-memory optimization must be measured, not guessed; no full 60 FPS sprite regeneration. |
| L05 | Partial | Russian private/portfolio quick start separated, limitations and profile rollback documented, installer source recipe. Native demo success and public documentation/license completion pending. |

## UI requirements and installer

Approved palette #1B1C1E / #FAF9F6, Segoe UI, rounded controls, original character and amber-eyed ICO retained. Tray, hidden windows, quiet resume, reconnect, independent show/hide remain. Installer prototype uses same palette/font/brand, actual bytes copied, integrity checks, cancellation, per-user dedicated demo destination, start-menu/optional desktop shortcuts, launch and removal preserving profile. Tested backend only using synthetic files, not a real EXE. No self-update, release packaging, signing, installer registry integration or actual Windows install performed. No demo autostart, as the demo is not the working client.

60 FPS is an active UI acceptance target (~16.67 ms); original sprite timer 85 ms changes artwork at about 12 frames/s and is not compositor FPS. Original artwork untouched; cannot promise 60 distinct character frames/s. Native frame-time measurements and CPU/RAM/GPU profiling are required. No Qt package or Windows VM was available in the test environment.

## Honest release verdict

Private candidate for further independent review and isolated Windows acceptance. Not a complete public release, security certification or finished installer. The actual component test log and byte comparison are provided separately. The next gates are native UI/Win32, verified dependency lock, installer build/clean install/update/uninstall, approved legal terms and authorized Core contract/activation/revocation/tool policy, with synthetic accounts only. No private infrastructure or owner data is in the archive.
