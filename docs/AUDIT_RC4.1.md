# Kit AI RC4.1 — targeted shortcut correction

Baseline: `Kit_AI_RC4.zip`, SHA-256 `eb7baab4962eaae104e79d08b26bd31a12bbf7f369c1820c3a8064259a17c179`, verified against the independent RC4 audit. No client code, assets, model files, working installation, server or credentials changed.

## RC4-01

PowerShell now returns a distinct warning (exit 3) for a foreign same-name shortcut intentionally preserved. Real errors retain precedence (exit 2 or other nonzero status). `manage` returns a boolean warning and raises on failure. `uninstall` records only actual failures as pending; the UI reports foreign links without asking for endless cleanup. Create mode also preserves existing foreign links and warns. The ownership rule (matching target path) is unchanged.

Four new tests cover uninstall/reinstall with foreign-skip result, retry after a genuine failure, process exit code classification, and structural ordering of the PowerShell status branches. The temporary file-tree operations are real; the subprocess result and foreign shortcut contents are synthetic. PowerShell/COM and NTFS were not executed here.

## Results

Linux/Python 3.13.5: 72/72 tests passed in 20.270 seconds. SQLite 3000/3000 pairs in 16 threads; external lock bounded at 1.002 s; HTTP cancellation 51 ms for body and headers with one POST each (loopback only). 56 Python paths compiled and parsed with Python 3.10 grammar. See TEST_RESULTS_RC4.1.txt.

## Release gates

- RC4-01 corrected at the backend/adapter level; native foreign link and locked owned link tests are still required.
- R01 remains open until an authorized actual test Core returns the stored agreement version. Use the existing read-only checker, no new registration or security downgrade.
- Windows GUI, DPAPI, actual OpenSSH, local models, responsiveness and clean install are pending. Full working installer, dependency lock, rights and release signing are pending.
- No broad refactor or new features. Exact 60 FPS is not a hard gate.

## Changed paths before report/log

- `README.md`
- `docs/START_RU.md`
- `docs/WINDOWS_ACCEPTANCE.md`
- `installer/README.md`
- `installer/install_backend.py`
- `installer/setup_ui.py`
- `installer/shortcuts.py`
- `setup.cmd`
- `tests/test_rc41_shortcuts.py`
