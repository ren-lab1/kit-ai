# Release candidate history

RC4 is a focused stabilization candidate. It preserves the approved visual design and original animation cadence; 60 FPS is an optional profiling reference, not a strict release gate. The R01 server contract must be checked before live activation. See [docs/CORE_CONTRACT.md](docs/CORE_CONTRACT.md).

RC4.1 is the targeted RC4-01 installer shortcut correction. Foreign links are preserved with a warning and do not hold the removal journal; actual shortcut-removal failures remain retryable. The entire client directory is unchanged from RC4. See [docs/AUDIT_RC4.1.md](docs/AUDIT_RC4.1.md) and [docs/TEST_RESULTS_RC4.1.txt](docs/TEST_RESULTS_RC4.1.txt).


RC4.2 incorporates the Windows parser/HTTP compatibility patch used in the RC4.1 field test, then narrowly fixes independent chat/character visibility, final window geometry snapshots, bottom-follow versus manual history reading, and missing Whisper handling. `setup.cmd` offers an explicit one-time download of the pinned multilingual Whisper small model (~486 MB) when no local model is present. `scripts/install_whisper.py --download` can be used after setup; existing models are not replaced. No model is downloaded during application runtime or demo setup. The Windows executable installer remains demo-only source. See [docs/AUDIT_RC4.2.md](docs/AUDIT_RC4.2.md).

RC4.3 changes only the chat composer integration: Enter sends, Shift+Enter inserts a newline, long drafts wrap, the field grows upward with a 145 ms easing animation and shrinks on clearing, capped at 156 logical pixels. The existing message renderer, send pipeline and history scroll controller are retained. The owner reported successful manual RC4.2 acceptance of the targeted fixes; RC4.3 native Qt acceptance is pending. Run `python scripts/check_rc43_composer.py` in the installed environment for the isolated Qt gate. See `docs/AUDIT_RC4.3.md`.

RC4.3.1 is a narrow composer layout hotfix: the three native icon buttons use their full fixed widget rectangle in bottom-aligned columns. No changes to the palette, icons, voice behavior or composer animation. The native gate additionally checks full-size geometry and rounded corners in both themes. Windows visual acceptance is pending.

RC4.3.1 was rejected by the Windows Qt gate: the native button had geometry 42x21 despite the layout change; the updater restored RC4.3. RC4.3.2 isolates the fixed-size buttons from layout negotiation using neutral 42x42 slots. The native gate is still mandatory and runs before the offline suite. Windows acceptance is pending. See [docs/AUDIT_RC4.3.2.md](docs/AUDIT_RC4.3.2.md).
