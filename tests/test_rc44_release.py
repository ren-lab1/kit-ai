"""RC4.4: local model presence and clean-export ignore regressions."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'client'))
sys.path.insert(0, str(ROOT / 'scripts'))
import whisper_assets
import install_whisper


class ModelPresence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, {'KIT_WHISPER_MODEL_DIR': ''})
        env.start()
        self.addCleanup(env.stop)

    def model(self, name='models/voice_model_small', vocab='vocabulary.txt'):
        folder = self.root / name
        folder.mkdir(parents=True)
        for file in (*whisper_assets.REQUIRED, vocab):
            (folder / file).write_bytes(b'fixture')
        return folder

    def test_complete_manual_snapshots_and_old_search_order(self):
        legacy = self.model('voice_model_small', 'vocabulary.json')
        self.assertEqual(whisper_assets.find_local_model(self.root), legacy)
        primary = self.model()
        self.assertEqual(whisper_assets.find_local_model(self.root), primary)
        (primary / 'model.bin').write_bytes(b'')
        self.assertEqual(whisper_assets.find_local_model(self.root), legacy)

    def test_zero_weight_and_each_missing_or_empty_required_file(self):
        folder = self.model()
        for name in (*whisper_assets.REQUIRED, 'vocabulary.txt'):
            with self.subTest(name=name):
                file = folder / name
                for empty in (True, False):
                    if empty:
                        file.write_bytes(b'')
                    else:
                        file.unlink()
                    with self.assertRaisesRegex(whisper_assets.WhisperModelIncomplete, name.replace('.', r'\.')):
                        whisper_assets.find_local_model(self.root)
                file.write_bytes(b'fixture')
        self.assertEqual(whisper_assets.find_local_model(self.root), folder)

    def test_override_does_not_fall_back(self):
        self.model()
        manual = self.model('manual', 'vocabulary.json')
        with patch.dict(os.environ, {'KIT_WHISPER_MODEL_DIR': str(manual)}):
            self.assertEqual(whisper_assets.find_local_model(self.root), manual)
            (manual / 'config.json').unlink()
            with self.assertRaisesRegex(whisper_assets.WhisperModelIncomplete, 'KIT_WHISPER_MODEL_DIR'):
                whisper_assets.find_local_model(self.root)

    def test_setup_incomplete_even_with_download_never_replaces(self):
        folder = self.model()
        (folder / 'model.bin').write_bytes(b'')
        with patch.object(install_whisper, 'CLIENT', self.root), \
             patch.object(sys, 'argv', ['install_whisper.py', '--download']), \
             patch.object(install_whisper, 'install') as install, \
             contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(install_whisper.main(), 2)
        self.assertIn('WHISPER INCOMPLETE', output.getvalue())
        install.assert_not_called()
        self.assertEqual((folder / 'model.bin').read_bytes(), b'')

    def test_setup_missing_and_complete_are_distinct(self):
        with patch.object(install_whisper, 'CLIENT', self.root), \
             patch.object(sys, 'argv', ['install_whisper.py']), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(install_whisper.main(), 1)
            self.model()
            self.assertEqual(install_whisper.main(), 0)
        self.assertIn('WHISPER MISSING', output.getvalue())
        self.assertIn('WHISPER PRESENT', output.getvalue())


@unittest.skipUnless(shutil.which('git'), 'Git not installed; run before publication')
class IgnoreRules(unittest.TestCase):
    def test_private_paths_at_root_and_nested_and_public_examples(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copyfile(ROOT / '.gitignore', root / '.gitignore')
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            def ignored(name):
                result = subprocess.run(['git', '-c', 'core.excludesFile=', 'check-ignore', '--no-index', '-q', '--', name], cwd=root)
                self.assertIn(result.returncode, (0, 1))
                return result.returncode == 0
            for name in ('device_key', 'device_key.pub', 'known_hosts', 'kit_activation_config.json', 'core_token.txt', 'access.bin', 'kit_settings.json', 'profile.lock'):
                for prefix in ('', 'nested/other/'):
                    with self.subTest(name=prefix+name):
                        self.assertTrue(ignored(prefix+name))
            for name in ('backup-old/file.py', 'nested/Backup2026/file.py', 'nested/BACKUP/file.py', 'Kit_backup_RC432_old/voice.py', 'models/voice_model_small/config.json', 'kit_rc44_update.py'):
                self.assertTrue(ignored(name), name)
            for name in ('client/kit_activation_config.example.json', 'client/kit_device_access.py', 'client/whisper_assets.py', 'docs/START_RU.md', 'tests/test_rc44_release.py'):
                self.assertFalse(ignored(name), name)
