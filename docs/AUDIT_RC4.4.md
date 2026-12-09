# RC4.4 — focused follow-up to the independent RC4.3.2 audit

The 250 source files of the RC4.3.2 source ZIP matched the product directory of the final independent-audit ZIP byte for byte. No server, working user profile, keys, model weights, GUI/composer, transport, or corrector changes are part of RC4.4.

- F01: `whisper_assets.py` checks nonempty `model.bin`, `config.json`, `tokenizer.json` and one vocabulary file (`vocabulary.txt` or `vocabulary.json`). Both voice and setup use the same local-only search, preserving the original priority and explicit override. Incomplete existing folders produce a distinct diagnostic and are not overwritten or downloaded over. This is a lightweight presence check, not a content hash or inference check of manually copied files. The existing pinned download and atomic publication logic are unchanged.
- F02: ignore rules cover the specified private names at any directory depth and conventional backup folder names. They do not prove that arbitrary private files are excluded, nor do they untrack existing Git files. Review a clean exported tree and staged diff and scan secrets before publishing. No live credentials are needed.
- F03: current README and Russian setup instructions use the checkout root and RC4.4 setup message. Historical release notes moved to `docs/CHANGELOG.md`.

## Executed locally

Linux, Python 3.13.5, Git 2.47.3. `PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v`: 99/99, 23.002 s. Six new tests include actual git check-ignore calls in a temporary repository. 3000/3000 SQLite pairs, 16 threads; cancellation/deadline regressions passed. Python source compilation and Python 3.12 grammar parsing passed for all 66 `.py`/`.pyw` files. No native Windows or PySide6 runtime was available in this environment. No model or production network traffic was used.

## Remaining gates

Close Kit and apply the separate source-only hash-verified updater to the existing RC4.3.2 tree. It runs the native Qt composer gate before the component suite and restores original source files on failures. Save the updater output. Run the existing staging client once, recognize one spoken phrase, close it and run the offline demo once. This is not a clean Windows install or public service acceptance.

Rights to redistribute code, artwork and third-party assets, LICENSE/NOTICE, reviewed clean public tree and secret scan remain required before GitHub publication. The public EXE and service remain separate release gates. Do not publish the staging directory or personal files.
