# RC4.3 — multiline composer

Scope: replace the single-line editor with a separate QTextEdit-based plain-text component. Enter sends, Shift+Enter inserts a newline, keypad Enter sends, held Enter does not repeatedly send; rich clipboard content is not interpreted as HTML. Existing keyboard image paste event filter, attachments, voice draft methods, controller reply handler, routing, renderer, history, window state, scroll controller and original animation assets are retained. Buttons remain bottom-aligned. The height is animated over 145 ms, bounded to 42–156 logical pixels; beyond that the composer scrolls internally. No idle animation timer is introduced.

## Evidence and limits

- Linux Python 3.13.5: 92 offline component tests passed (89 prior and 3 additional); Qt was not installed. These tests are not evidence of actual visual smoothness.
- Native Qt gate: `scripts/check_rc43_composer.py` uses synthetic history in a standalone widget; no server or profile data. It checks keyboard input, plain paste, wrapping, capped growth/shrink, bottom following, manual reading, and draft compatibility. The hash-checked updater runs this gate and the offline suite before accepting the change, rolling back its source changes on failure. Native Windows results are pending.
- Manual native acceptance: type and paste multiple paragraphs in both themes; press Shift+Enter and Enter; resize the chat and check the lower controls stay aligned. Read earlier messages while editing, then send and verify scroll-to-bottom, restored history and microphone/attachment interaction. Confirm smoothness visually. No claims of fixed frame rate or zero bugs.
- No changes to the deployment, Core, activation, v14 corrector, model files or persistent settings. The previous release gates (licensing, installer and registration) still apply.
