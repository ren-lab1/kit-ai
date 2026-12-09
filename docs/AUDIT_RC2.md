# Kit AI RC2 — remediation and release gate report

## Scope

Source-only candidate derived from `Kit_AI_RC1.zip` (SHA-256 `a3ebc9f6433fcce9df16820da84e47a9ecfcd69535cd287346c53dd801d5c22c`). The independent RC1 review dated 9 December 2026 is the basis for the remediation IDs below. RC1 and the original audit ZIP were not modified. No live Core, real account, production SSH or AI provider was contacted. This candidate is not yet a supported installer or public release.

## Remediation status

| ID | Change in RC2 | Evidence / remaining gate |
|---|---|---|
| B01 | No license or rights fabricated | **Open:** project license, animation and icon provenance, model/package/provider terms must be approved before redistribution |
| B02 | Separate demo profile, explicitly synthetic answers, no Core or model calls; separate minimal setup and Pythonw launch | Brain demo branch verified with simulated Qt signals; native demo/shortcut pending. Release config/approved terms still absent. |
| B03 | Expanded Windows acceptance and optional UI lifecycle test | **Open:** Windows end-to-end including clean enrollment, real models, DPAPI, ACL, actual OpenSSH |
| H01 | History origin column, legacy rows default to local. Chat only reuses tagged chat pairs; document/search sends selected content only. | Actual Brain.run payload tested with simulated Qt; no local OCR, image, screen or document history in client payload. Server-side context not audited. |
| H02 | Serialized SQLite transactions, 1-second database busy timeout, startup history read in worker, GUI uses in-session cache. Writes occur in worker including animation commands. | 3,000 pairs/16 threads, external lock, result signal despite simulated failure. External database locks may still prevent persistence. History remains in plaintext. |
| H03 | Separate capture/worker/paste states; guarded clipboard snapshot and delayed restoration after paste; newer clipboard revisions not overwritten intentionally. | **Windows pending:** no universal acknowledgement of paste completion; best effort, not a guarantee. May refuse to restore if ownership changes; verify real applications and rich clipboard formats. |
| H04 | Core socket cancellation and total deadline in actual Brain call; no retry POST; exit requests interruption and waits for active QThreads. | Loopback slow headers/body and deadline tests passed. Cancellation cannot guarantee server stopped processing. Native voice/model/document cancellation and shutdown still need acceptance. |
| M01 | Stop and delete previous fade/help animations; no change to character animation frames. | Static change; optional 100-cycle Qt check provided, not executed here. |
| M02 | Decode scaled image where Qt decoder permits; encode PNG/base64 in worker; update waiting label instead of rebuilding all history at each progress update. | Native GUI frame timing pending. Full history rendering on a new answer remains; heavy decoding can still cost memory. |
| M03 | Stop document text accumulation at 10,001 characters; bound Office decompressed size/count and workbook reads; guaranteed workbook/file closure. | Component tests pass. No isolated parser process or hard decompression/CPU budget for arbitrary PDF; remain cautious with untrusted files. |
| M04 | Local vision transport bypasses environment proxies, refuses redirects, filters remote model metadata and selects exact local model name. | Static transport policy, actual Ollama offline check pending. Does not prove a separately configured local Ollama server cannot relay data. |
| M05 | Search payload contains only the chosen search query, expanded query explicitly displayed for consent. | Actual Brain.run payload test with synthetic data. Server-to-provider transmission not examined. |
| M06 | One corrector computation even if toggled off/on, one playback thread at a time; delayed clipboard work awaited during exit. | Static implementation; actual thread lifecycle and voice/corrector native behavior pending. |
| M07 | Plaintext history location/limitation documented; provenance migration preserves display. | **Open:** retention/clear-history UI and optional encryption are not implemented. |
| M08 | Sanitized SSH error classification and reconnect from tray; no raw SSH stderr emitted in logs. | Diagnostic classification tested. Existing GET / -> 501 readiness contract retained for compatibility; real SSH and readiness protocol changes pending Core review. |
| M09 | CI workflow for portable component tests; separate demo setup; existing Windows environment check/lock recording retained. | **Open:** validated Windows lock, dependency vulnerability scan and CI run. Requirements remain unpinned; do not call build reproducible yet. |
| M10 | Fifteen new named audit tests; optional native Qt lifecycle script. | 34 unittest methods, one of them containing 118 mocked v14 checks. Native tests not executed. |
| M11 | Hide unsupported deep-thinking UI switch; preference retained but not advertised as a working feature. | Restore only after Core protocol supports it. |
| L01–L05 | Duplicate settings write removed; help reflects Core routing; new modules separated. | No full style/unused-code cleanup or major controller split in this pass. Ruff/formatter not installed; no full PEP 8/SAST claim. Further changes after native baseline. |

## Agreed desktop UX

- Resume of an enrolled account performs the existing HTTPS/SSH/session checks silently. Error or changed agreements can display a dialog; first-run registration and the approved onboarding transition remain. Registration is automatic after form/agreement acceptance, no manual activation code. No authorization bypass or owner fallback.
- `Qt.Tool` character and chat windows retained; tray menu provides show/hide chat, show/hide character, settings, reconnect and exit. Existing profile QLockFile prevents duplicate instances; second launch currently reports that profile is already open (does not forward focus). If tray is unavailable, character remains recoverable. Native verification required.
- Console-free `launch.pyw` is meant for a shortcut to the isolated Pythonw interpreter. Staging CMD remains intentionally available for diagnostics. Per-user autostart is explicit and release-only, with separate registry value. No registry change in this build process.
- Approved ICO/PNG integrated into tray, shortcut and application window icon. Existing 144 character PNGs and v14 language engine remain unchanged; installer visual specification retained in `INSTALLER_UI.md`. No standalone installer EXE, code signing or installer runtime test yet.
- Target 60 FPS only during active UI transitions, no continuous 60 FPS idle loop; actual frame times, CPU/RSS/GPU and long-session stability are **not measured here**. Native smoke test is not a FPS benchmark.

## Test scope

See `TEST_RESULTS_RC2.txt` for the actual source test log and `RC2_COMPARISON.json` for hash and syntax comparison. Linux/Python 3.13 tests used real SQLite, synthetic files and loopback HTTP. Brain orchestration was exercised using simulated Qt signals, not a running GUI. Corrector v14 uses mocked dictionaries/Ollama in regression tests. No native Windows or real Core/model workload has been tested. Full Windows dependency validation and license clearance are required before distribution.

## Next step

Review this private candidate with the independent auditor. Then run the demo and native Windows acceptance on a separate copy; the staging configuration can be copied locally without secrets, but the existing test profile's history will be migrated in place (back it up locally first). Do not use the owner profile. Review the current Core separately, then build/sign and test the installer on a clean Windows profile. Do not publish this ZIP as a finished product.
