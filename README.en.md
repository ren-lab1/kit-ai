# Kit AI — desktop assistant | RC4.4

Kit AI is a Windows desktop assistant with an animated character, a PySide6 chat interface, local speech recognition, local image analysis and an experimental text corrector. Chat and document requests use a separate Kit Core service through an authenticated SSH tunnel; image recognition and the global text corrector use local models. This package is a **client source release candidate**, not an installer or a public production release.

## Project layout

```text
Kit_AI_RC4.4/
  client/                       Application code and resources
    kit.py                      Desktop character and chat controller
    ui_widgets.py               Reusable Qt controls and dialog behavior
    message_entry.py            Animated multiline plain-text composer
    window_geometry.py          Pure resize calculations
    animation.py, frames/       Animation state and original frames
    themes.py                   Theme configuration
    brain.py                    Request orchestration (Qt worker)
    agent.py, commands.py       Intent routing and supported local actions
    history_store.py             Atomic writes, read-only reads and provenance
    enrollment.py, profile_paths.py  Validated consent and isolated version data
    preferences.py, local_io.py, atomic_export.py  Validated settings and atomic exports
    lifecycle.py                 Background shutdown state
    local_transport.py, document_worker.py  Cancellable local model and isolated document parse
    image_loader.py, chat_history_view.py, full_answer.py  GUI rendering and attachments
    desktop_tray.py, windows_startup.py  Desktop lifecycle and opt-in startup
    demo_mode.py                 Offline synthetic showcase
    codefiles.py                Markdown rendering and code export
    voice.py, kit_ocr.py         Local speech and image text processing
    corrector_engine.py         Local v14 proofreader (Beta)
    kit_corrector.py            Windows hotkey and guarded clipboard adapter
    activation_config.py        Deployment configuration validation
    kit_activation_client.py     HTTPS enrollment protocol
    kit_device_access.py         Windows DPAPI and device identity
    kit_participant_first_run.py Participant startup and profile lifecycle
    kit_first_run_preview.py     Welcome screen and agreement form
    kit_onboarding_motion.py     Onboarding animation
    core_client.py, ssh_tunnel.py Restricted Core connection
    websearch.py                 Local follow-up query expansion (search via Core)
  tests/                        Offline regression and stress tests
  scripts/                      Local environment and staging setup tools
  docs/                         Review, limits and Windows checklist
  installer/                    Source-only branded private demo setup prototype
  launch.pyw                    Console-free GUI entry point
  setup_demo.cmd / run_demo.cmd Offline showcase with separate profile
  setup.cmd                     Isolated Windows venv and smoke checks
  run_staging.cmd               Existing closed test deployment only
  run.cmd                       Release mode (requires approved deployment)
```

The onboarding module names are retained for import compatibility; they are used by the actual first-run workflow. The client remains participant-only; the server and owner/admin UI are not contained here.

## Requirements and local setup

Windows, Python 3.12 (the original snapshot reported Python 3.12.10), Windows OpenSSH Client, Ollama on loopback, a local CTranslate2 Whisper model, and a compatible configured Kit Core endpoint. `requirements.txt` contains direct dependencies; exact versions must be recorded and checked on the target machine before public release. The setup script creates an isolated `.venv`, runs `pip check`, the offline test suite and a native Windows environment check, then records installed versions to `requirements.local-lock.txt` (reused on subsequent local setup). No dependency on an existing owner Python installation is needed by the RC code. An actual Windows dependency lock and installer EXE remain release gates.

For Russian setup instructions, see [docs/START_RU.md](docs/START_RU.md). The owner exercised the closed Windows staging client through RC4.3.2 and reported the final composer layout working. The independent RC4.3.2 audit ran 93 offline tests; it did not independently verify the live server or native Qt. RC4.4 requires a recorded Windows composer gate, one voice smoke test and an offline demo launch. The component suite uses real local component code and simulated model/network responses where necessary.

## Privacy and security boundaries

- Enrollment uses certificate-verified HTTPS and a configured Ed25519 host-key pin for SSH.
- The participant token is kept in memory during the session; its local receipt is protected by Windows DPAPI. The private device key is protected by the user's Windows ACL. Local chat history itself is not encrypted. RC4 deliberately retains RC3’s separate mode-specific `rc3` history/settings directories (no new migration); previous identity/receipt and lock are retained. The older shared RC1/RC2 database is not migrated or made safe by RC4. Explicit deletion of this profile’s local history is available in settings; it does not delete Core data.
- The Core client never falls back to an owner token, key, or hardcoded production endpoint. It connects only through the configured loopback tunnel and does not follow redirects or automatically retry chat POSTs.
- The global corrector runs locally using Ollama; it is Beta and may miss or miscorrect language errors. It uses guarded selection verification, but no guarantee of semantic preservation is possible.
- Ordinary chat pairs explicitly tagged as chat may be reused as Core context. Legacy, local OCR/vision, document and search history are excluded from automatic context. Document text is sent only after choosing the file and confirming remote analysis; search sends the selected query only. Chat and document text are sent to the configured Core. Do not send sensitive material to an unapproved deployment. Source configuration, keys, data, logs and models are intentionally excluded.

## Offline showcase (Windows)

From Windows CMD in the root of the extracted project, run `setup_demo.cmd`, then `run_demo.cmd`. This uses a separate versioned demo profile and synthetic replies; no Core, activation, real models, external browser links or microphone. The owner previously exercised the native demo on Windows; a recorded RC4.4 demo launch remains a publication gate.

## Tests

```console
python -m unittest discover -s tests -v
```

See [docs/AUDIT_RC4.md](docs/AUDIT_RC4.md) for what was actually checked and remaining release gates. This is not a security certification or end-to-end performance benchmark.

## Licensing and release status

A public source license, animation asset provenance, third-party model/package licenses, and the Core provider's distribution/use terms must be confirmed before redistribution. The included agreement is a staging draft and must not be used for a public release. No public deployment address or production secret is embedded. Do not publish this candidate unchanged.

The `installer/` directory is a source-only **private demo** setup prototype with a Windows build recipe. No installer EXE has been built. See `installer/README.md`; the working release installer and public distribution gates remain open.

## RC4.4 scope

- Local Whisper presence requires nonempty weights, configuration, tokenizer and a supported vocabulary file. Existing incomplete directories are reported, not overwritten; file presence does not prove inference.
- Git ignore rules cover common private filenames at any depth and backup directories. Ignore rules are not a security guarantee: publish only from a reviewed clean source copy, never from a working staging directory. Review tracked files and the staged diff and perform a secret scan before pushing.
- Current setup instructions use the checkout root and `RC4.4 SETUP OK`. Earlier release notes are in [docs/CHANGELOG.md](docs/CHANGELOG.md).

The public source release still requires confirmed rights/LICENSE/NOTICE, reviewed clean export and recorded Windows checks. Public EXE distribution and service operation remain separate, unapproved release stages.
