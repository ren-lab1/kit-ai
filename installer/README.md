# Kit’ AI — private demo installer prototype

**Source-only; no EXE has been built or run in the current Linux environment.**

This is the implementation of a first branded installer for the isolated, synthetic demo. It does not activate or install the real assistant, local models or the working Core service. It does not modify existing Kit folders. It targets a stable `%LOCALAPPDATA%\Programs\Kit AI Demo` and refuses to replace an existing directory. Install/uninstall operate on a dedicated manifest-controlled tree. User data is stored separately and retained on uninstall. The source UI uses Segoe UI, dark/light palettes, rounded controls, original ICO, easing, real copy progress, safe cancellation, optional desktop and default Start-menu shortcut. No auto-start in demo.

`build_demo.ps1` is an unvalidated Windows build recipe. In a **fresh separate Windows build environment** with Python 3.12, tested versions of PySide6 and PyInstaller already installed, and confirmed rights to all included files, run from the project root (PowerShell):

```powershell
.\installer\build_demo.ps1 -Python "C:\path\to\validated\python.exe"
```

The script is intended to build a frozen demo `KitAIDemo.exe`, produce a SHA-256 file manifest, and build `installer-build\setup\KitAI-Demo-Setup.exe`. It refuses an existing build directory. No downloading is performed by this recipe. Do not use the owner's venv, release secrets or live models. Do not bypass PowerShell policy or Windows security. Hash checking detects corruption; it is not digital signing or proof of authenticity.

Backend tests use synthetic files and prove copy/manifest, cancellation, traversal rejection, preservation of profile and refusal to delete unexpected files. Real shortcut creation, PyInstaller data path, frozen Qt launch, DLLs, model-free clean Windows, DPI, access, file-in-use handling, installer cancellation/rollback and Windows Defender acceptance remain mandatory tests. Removal currently runs through the same setup program, not Add/Remove Programs; updates and code signing are not implemented. RC4 records a manifest-bound removal journal before renaming the verified installation. Partial cleanup/shortcut removal can be retried from the same setup screen or after restart. New installation is blocked until cleanup succeeds. Unknown folders, foreign/modified files and links are never automatically removed. The journal requires same-volume hard links (standard NTFS); if unavailable, removal stops before commit. Old RC3 unjournaled temporary folders are not auto-deleted. Windows file-in-use and crash recovery remain native acceptance tests. No public release until licensing and native acceptance.

RC4.1 distinguishes a foreign same-name shortcut from an actual shortcut operation failure. The former is preserved, reported as a warning, and does not prevent reinstall; genuine failures keep the journal retryable. Tests mock the PowerShell subprocess response and use a real temporary installation tree. Native COM/NTFS behavior must be confirmed on Windows.
