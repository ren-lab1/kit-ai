"""Install the pinned multilingual CTranslate2 Whisper model, never owner files.

No network unless --download was explicitly requested. Existing models are kept.
"""
import argparse
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / 'client'
REPO = 'Systran/faster-whisper-small'
REVISION = '536b0662742c02347bc0e980a01041f333bce120'
MODEL_SHA256 = '3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671'
FILES = ('config.json', 'model.bin', 'tokenizer.json', 'vocabulary.txt')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def install(target, download_file, *, expected_sha256=MODEL_SHA256):
    """Publish only a complete verified snapshot. Never replace a model folder."""
    target = Path(target)
    if target.exists() or target.is_symlink():
        raise FileExistsError('Model directory already exists; not replacing it.')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.whisper-install-', dir=target.parent) as temp:
        stage = Path(temp) / 'model'
        stage.mkdir()
        for name in FILES:
            download_file(name, stage)
        if any(not (stage / name).is_file() or (stage / name).is_symlink()
               or (stage / name).stat().st_size == 0 for name in FILES):
            raise RuntimeError('Downloaded Whisper snapshot is incomplete.')
        if digest(stage / 'model.bin') != expected_sha256:
            raise RuntimeError('Whisper weights SHA-256 mismatch.')
        # Keep only expected model files; do not install downloader cache or links.
        clean = Path(temp) / 'ready'
        clean.mkdir()
        for name in FILES:
            shutil.move(str(stage / name), str(clean / name))
        if target.exists() or target.is_symlink():
            raise FileExistsError('Model directory appeared during download; not replacing it.')
        clean.rename(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true', help='Download ~486 MB from Hugging Face')
    args = parser.parse_args()
    sys.path.insert(0, str(CLIENT))
    from whisper_assets import find_local_model, WhisperModelIncomplete
    try:
        find_local_model(CLIENT)
    except WhisperModelIncomplete as error:
        print('WHISPER INCOMPLETE: ' + str(error), file=sys.stderr)
        print('Existing files kept. Restore the missing files or move the incomplete folder manually.', file=sys.stderr)
        return 2
    except OSError:
        print('WHISPER CHECK FAILED: existing files kept.', file=sys.stderr)
        return 2
    except RuntimeError:
        if not args.download:
            print('WHISPER MISSING: optional download required.')
            return 1
    else:
        print('WHISPER PRESENT: existing model kept (inference not tested).')
        return 0
    try:
        from huggingface_hub import hf_hub_download
        def download_file(name, directory):
            hf_hub_download(repo_id=REPO, revision=REVISION, filename=name,
                            local_dir=str(directory), token=False,
                            endpoint='https://huggingface.co')
        print('Installing pinned multilingual Whisper small (~486 MB)...', flush=True)
        install(CLIENT / 'models' / 'voice_model_small', download_file)
    except Exception as error:
        print('Whisper installation failed (' + type(error).__name__ + '). Existing files kept.', file=sys.stderr)
        return 2
    print('WHISPER INSTALLED: weights SHA-256 verified; inference not tested.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
