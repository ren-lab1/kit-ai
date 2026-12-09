# Kit AI — Windows desktop AI assistant

**RC4.4 · Beta · learning project and portfolio**

[Русская версия](README.md) · [Quick start (RU)](docs/START_RU.md) · [Changelog](docs/CHANGELOG.md)

Kit AI is a desktop assistant combining an animated character, AI chat, local speech recognition and everyday text automation. Built as a hands-on learning project using AI-assisted development tools.

<p align="center">
  <img src="docs/media/character.gif" width="300" alt="Character animation compiled from project frames" />
  <br/><sub>Asset-based animation preview, not a screen recording.</sub>
</p>
<p align="center">
  <img src="docs/media/chat-preview.png" width="320" alt="Dark chat interface" />
  <br/><sub>Actual RC4.1 screenshot; RC4.4 adds an expanding multiline composer.</sub>
</p>

## Features and architecture

- PySide6 desktop chat and animated companion, independent window visibility, system tray, light and dark themes, 145 PNG resources.
- Multiline composer, Markdown, SQLite history and text/code export.
- Local Whisper speech recognition, Ollama image analysis and v14 Beta text correction via a global hotkey.
- Isolated document extraction, chat, approved document analysis and web search via a configured Kit Core.
- HTTPS enrollment, SSH host-key pinning, restricted tunnel and reconnection.

See the [architecture diagram in the Russian README](README.md#архитектура). This repository contains the client, offline demo, tests and source-only demo installer prototype; current Kit Core code, model weights and deployment credentials are not included.

## Quick start

Windows 10/11 and Python 3.12. Open CMD in the checkout root:

```cmd
setup_demo.cmd
run_demo.cmd
```

Initial dependency installation requires internet access. The demo then runs offline using labelled synthetic replies and an isolated profile. Voice, local models, text correction, registration, web search and Core are disabled. The working mode requires an approved Core deployment and local models. No public registration, finished EXE installer or public production service is provided.

## Verification

RC4.4: 99/99 component tests in the Linux build report. RC4.3.2: 93/93 in a separate AI-assisted component audit; no new critical finding confirmed in the audited client scope. SQLite stress test: 3000/3000 pairs, 16 threads. Owner-reported RC4.4 Windows smoke checks cover working-client startup, voice recognition and offline demo. Native independent Windows acceptance, clean install, long-run profiling and current server audit remain open. Some component tests simulate models and network operations.

```cmd
python -m unittest discover -s tests -v
```

Prepare dependencies as described in [START_RU](docs/START_RU.md). See [RC4.4 report](docs/AUDIT_RC4.4.md), [Windows acceptance](docs/WINDOWS_ACCEPTANCE.md) and [CI configuration](.github/workflows/components.yml).

## Privacy and security boundaries

Enrollment uses certificate-verified HTTPS and configured SSH host-key pinning. The participant receipt is protected by Windows DPAPI, the private device key by Windows ACL; local chat history is not encrypted. Chat and approved extracted document text can be transmitted to the configured Core. Local Whisper and Ollama processing use local models. The demo does not contact Core or local model endpoints. The client audit is not a security certification or current server audit.

## Author and development approach

Mikhail ([@ren-lab1](https://github.com/ren-lab1)) is a beginner learning software development, AI integration and automation. My contributions include defining the product, working on the interface and character, directing AI-assisted implementation, setting up the test environment, manual testing, identifying regressions, verifying fixes and publishing the repository. AI tools assisted with code, graphics and separate reviews. This portfolio is not a claim of writing every line manually or of commercial experience.

## Usage and licensing

The repository is presented publicly for portfolio review. No project-wide open-source license has been selected. Publication is not an additional grant of open-source reuse rights. GitHub terms and applicable rights still apply. Third-party dependencies, models and assets retain their respective terms; asset provenance and redistribution obligations have not been fully verified. See [licensing status (RU)](docs/LICENSING_STATUS.md).
