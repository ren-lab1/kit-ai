# Kit AI RC4 — focused stabilization and acceptance handoff

Baseline: `Kit_AI_RC3.zip`, SHA-256 `d9f07486df4ec358b067b3aa69af196731ce01ccf4da0a8634fc5515bcb7f461`, matching the independent RC3 audit. Work was done in a newly extracted copy, not the working installation. No live Core/VPS, private account, personal history or models were accessed. No new dependencies or feature expansion. The approved visual design, original character frames and v14 language engine are unchanged. Smooth, responsive interaction is the acceptance criterion; exact 60 FPS is not a mandatory release gate.

## Findings from the independent RC3 audit

| Finding | RC4 disposition | Evidence / limit |
|---|---|---|
| R01 / N02 — server consent status compatibility | Client-side contract and retry improved; server gate remains open | `client/enrollment.py`, `client/kit_participant_first_run.py`, `scripts/check_activation_contract.py`. A missing or mismatched version is still rejected. After persisting a valid enrollment receipt, first-run retry uses status/session instead of register. Synthetic tests reproduce missing field, recovery, different account, revocation and UI retry path. No actual current server code in the archive; no claim that current server returns the required field. See CORE_CONTRACT.md. |
| R02 — installer removal after commit | Implemented and component-tested | `installer/install_backend.py`, `installer/setup_ui.py`: journal published before same-volume rename; validated remaining tree, pending cleanup and shortcuts, retry after restart, block reinstall while pending. Foreign data and unknown quarantines preserved. Dedicated installer-process QLockFile. NTFS, file-in-use and Windows shortcuts are still native gates. |
| R03 — retained viewers | Implemented; structural test, native count pending | `client/full_answer.py`, `client/kit.py`: both full-answer and code viewer call deleteLater in finally. Windows lifecycle script checks 50 repetitions each, not run here. |
| R04 — history/voice race | Implemented and controller-tested | `client/lifecycle.py`, `client/kit.py`: reserve history operation before modal confirmation, exclude queued Brain/Voice results, guard reentrant reply and new recording, release reservation on cancellation/failure/completion. Native nested event loop test pending. |
| R05 — export can truncate existing file | Implemented and component-tested | `client/atomic_export.py`, `client/kit.py`: write/fsync temporary in same directory then os.replace; remove temporary on failure; suppress same normalized path while an export is queued. Tests inject fsync and replace failure and verify previous bytes. Windows locks/native file system test pending. |

## Remaining mandatory acceptance gates (not a new refactor cycle)

- R01/N02: test the current authorized Core contract before running real activation; if missing, change the test server with its actual source and stored consent version. No fallback that skips validation. N08: confirm server-side tool policy if claiming internet disabled for all chat. M08/N04: legacy readiness probe is not authenticated health; session is verified separately. SSH/core client modules remain byte-identical to RC3.
- H03: native clipboard behavior, delayed paste and rich formats. H04/M06/N03: voice inference/playback/native I/O can still delay shutdown; RC4 reports prolonged waiting in tray/chat, does not kill workers unsafely. Test normal and fault exit; do not claim a bounded shutdown for hung native operations.
- H01/N01: retain the isolated `rc3` data directory in RC4, avoiding another migration and preserving RC3 history. Never use RC1 with RC2's shared history or import RC3/RC4 data into the older profile. No old profile modifications in this build. B01: licensing/asset provenance and distribution permissions are still undecided; do not publish without them.
- B02/B03/M09/M10/L05: clean Windows demo, actual runtime dependency lock and native tests; no proof of Windows CI, dependency vulnerability scan or real installer EXE. Installer remains a demo-only source prototype; work-mode EXE/update/rollback/signing not supplied.
- M02/M03/L04: verify responsive UI, repeated viewers, large messages, files/Job Object, voice and resource use. Component tests do not establish GUI FPS or Windows native memory behavior. M07: local history is plaintext, explicit clearing exists; no forensic erasure or retention guarantee. L02/L03: no gratuitous broad refactor; residual style and architecture polish deferred unless a demonstrated defect requires it.
- Existing features: real Windows chat, microphone, OCR/vision, documents, search, correction, character and tray, autostart, activation, disconnect/reconnect, clean exit. Use the complete WINDOWS_ACCEPTANCE checklist. Production server and owner installation must remain untouched until explicitly approved.

## Actual local testing

See `TEST_RESULTS_RC4.txt` for the full component test log. 53 existing tests plus 15 new tests passed (68 total). Tests use synthetic data, Linux loopback HTTP, mocked Qt/controller dependencies and temporary files. No native PySide6 installed here. `scripts/check_ui_lifecycle.py` is an additional unrun Windows test, not a measured FPS result. `scripts/check_activation_contract.py` is opt-in and was not run against the test server. See `RC4_COMPARISON.json` for source comparison and preserved resource hashes.

## Release decision

Ready for focused independent review of the changes and isolated Windows demo/client acceptance, not approved for real activation until R01 is verified. Public release and working EXE are not complete. Remaining platform/server/license gates require actual evidence, not more paper audits. The next step is a read-only contract check and real Windows acceptance, with fixes only for confirmed failures.
