# Windows acceptance checklist — RC4.2

Record the build, Python and package versions, Windows version, machine CPU/GPU/RAM, test date and results. Compare against the original test client. Use synthetic content; do not attach personal logs, tokens or history.

| Scenario | Expected | Status |
|---|---|---|
| `setup.cmd` | Isolated venv, pip check, offline tests, actual Qt and dictionary checks pass | Pending |
| Staging profile resume | Existing participant account confirmed silently; no duplicate enrollment or technical window | Pending |
| Tray and shortcut | Tool windows absent from taskbar; open/hide chat and character independently; fallback if tray unavailable | Pending |
| Autostart | Only release mode, off by default, explicit opt-in; no changes to owner entry | Pending |
| Clipboard | Notepad/Word/browser, rich clipboard, delayed paste and concurrent copy; original preserved when safe | Pending |
| Demo | No Core or Ollama calls; distinct label and profile | Pending |
| First-run animation | Approved welcome and transition, no duplicate global hotkey | Pending (use separate authorized account if needed) |
| Chat | Core answer, cancellation, history persistence; no duplicate POST | Pending |
| Resize, theme, fonts, scroll | Same behavior as baseline, no rendering regressions | Pending |
| Character visibility and animation | Hide/show, idle, move, close chat independently | Pending |
| Microphone | Start/stop/cancel, speech recognition and error handling | Pending |
| Images, screenshots | Local vision, OCR, code and unreadable text handling | Pending |
| Documents | TXT/PDF/DOCX/XLSX including size limits | Pending |
| Corrector | Ctrl+Shift+K, ordinary and multiline text; known Beta limitations | Pending |
| Corrector selection safety | Change selection/window mid-request; no unintended replacement | Pending |
| Network failure | Disconnect/reconnect test network; no double submissions | Pending |
| Exit | No orphan window/tunnel after quitting; no hung worker | Pending |
| Resource profiling | 10 min idle, repeated chat, voice and vision; record CPU, RSS, GPU separately | Pending |
| Clean install | New Windows user/VM without owner directories or inherited PYTHONPATH | Pending |

## Stress-test stages

1. Baseline: measure process and Ollama separately in idle, chat, corrector, vision, voice. Record median, peak RAM and CPU, and responsiveness.
2. Repeated local work: 30 chat opens/closes, 30 theme changes, 20 resize sequences, 20 short and 5 long corrections, 10 voice recordings, 10 image requests. Track memory after activity and idle; investigate sustained growth, hangs and orphan processes.
3. Run offline component tests repeatedly and compare with baseline. A passing SQLite stress case is not proof of end-to-end capacity.
4. For Core, use a separate approved server snapshot and synthetic accounts/model provider; step concurrency gradually (1, 2, 5, 10), record throughput, p50/p95 latency, errors, resource use and isolation. Do not run uncontrolled requests against production or the paid model quota.

Release gate: no crashes/data loss, no authorization or isolation failures, no regression in existing core features, documented known Beta limitations, validated dependency lock and licenses, approved configuration and terms. Full UI, native hardware, memory profiling and actual current server load remain unverified in this candidate.

Smooth and responsive interaction without visible stutter, flicker or freezes is the acceptance criterion. 60 FPS is a profiling reference, not a hard release gate. If needed, measure actual Windows presentation/frame intervals; the Qt lifecycle script does not measure compositor FPS. Preserve the approved character sprite cadence. Test 100%, 125%, 150% and 200% DPI, rapid theme changes, resize and tray interactions.

## RC3 additions

- Confirm legacy history file bytes unchanged after staging RC3 work. Compare distinct profile paths; do not copy RC3 history to RC1.
- Verify agreement mismatch, stale/missing status terms version, invalid receipt, valid resume without extra registration, revocation and role/pin errors with the authorized test Core.
- Test quit while image decode, export, settings write, history deletion, document parse, local Ollama, OCR, voice and playback are active. New actions blocked; no orphan subprocess and no destructive forced exit. Record delays.
- Test Windows parser Job limit and timeout on synthetic oversized/slow documents; parser is not an OS sandbox.
- Test full-answer preview, raw full copy, individual code-block export, and long history under theme/resize/scroll stress. Record p50/p95/p99 frame times from actual presentation tool; do not equate timer intervals with FPS.
- Check clipboard fallback and restoration across focus changes, same-application copy, slow paste, rich formats.
- Test private demo installer separately: build frozen artifacts, clean install, Start/desktop links, cancel, corrupt payload, no admin, already-installed refusal, uninstall while open, user-data preservation and no foreign files deleted. Release installer/update/signature are separate gates.

## RC4 focused checks (all native checks pending)

- Before real activation, run the opt-in staging contract check and confirm R01, including first activation and existing-account resume without a duplicate enrollment. No downgrade of TLS, pin, DPAPI, or consent validation.
- Test retry from first-run after a receipt has been saved but Core/status fails. Retry must use the existing receipt and not register again.
- Run `scripts/check_ui_lifecycle.py`: repeated fade and full-answer/code viewer lifecycle. Compare RSS over repeated cycles; object count must return to baseline.
- Try clearing history during voice recognition, while a reply is queued, while the confirmation modal is shown and during shutdown. No overlapping producers or resurrected messages.
- Export to a locked existing file, simulate a write failure, then retry. Existing contents must survive failure. Verify simultaneous exports to the same path are not queued.
- Demo setup: lock a payload file and a shortcut; verify retry before/after rename, restart during cleanup, retained data and no deletion of unrelated files. Validate NTFS journal publication and lock on Windows.
- Quit during recording, playback, transcription, or file I/O: visible waiting status, no new work and no orphan processes; native operations that do not return still require investigation, not a forced destructive exit.

## RC4.1 shortcut acceptance (native, pending)

Use a disposable Windows user/VM only. Install the frozen demo, replace its Desktop shortcut with a same-name shortcut targeting an unrelated harmless application, and retain a hash of the foreign .lnk. Uninstall using the demo setup: the foreign link must remain byte-identical, the removal journal must be gone and reinstall must be permitted. Reinstall must preserve the link and show a warning. Independently test a genuinely blocked product-owned shortcut (e.g. denied deletion in a disposable profile): cleanup must remain pending until the deletion succeeds. Check the Start menu and Desktop separately. Do not alter unrelated real user shortcuts.


## RC4.2 targeted acceptance (pending on native Windows)

- Run `scripts/check_rc42_ui.py` using the existing Windows venv. The script uses synthetic history, temporary preferences and simulated tray availability, never activates or accesses Core. Confirm the real tray manually.
- Send a long real reply with VPN on: bottom follow remains active when already at bottom; manual wheel/scrollbar movement up is respected, including while a reply is being laid out. Scroll down to resume follow. Verify copying links/code after a long batched rebuild.
- Quit and restart in all four visibility combinations; check geometry immediately after moving/resizing and closing via tray. Verify Alt+F4, tray fallback, absence of an orphan window, and monitor changes.
- Existing Whisper is retained. On a disposable clean installation, approve the model download, check the hash/atomic publish, disconnect network and recognize a test phrase locally. Also test a declined/failed download and repeated microphone clicks without weights. Device-level meter must still work without weights.
