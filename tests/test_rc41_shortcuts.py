"""RC4-01: preserve foreign links without blocking reinstall.

The subprocess boundary is mocked; COM and filesystem link ownership on
Windows must still pass native acceptance. Backend uses real temporary files.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'installer'))
from install_backend import install, manifest_for, removal_pending, uninstall
import shortcuts


class ShortcutConflict(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bundle = self.root / 'bundle'
        self.bundle.mkdir()
        (self.bundle / 'KitAIDemo.exe').write_bytes(b'synthetic demo')
        self.target = self.root / 'programs' / 'Kit AI Demo'
        self.manifest = manifest_for(self.bundle)
        install(self.bundle, self.target, self.manifest)
        self.foreign = self.root / 'Desktop' / 'Kit AI Demo.lnk'
        self.foreign.parent.mkdir()
        self.foreign.write_bytes(b'foreign synthetic link')

    def manage(self, code, *, remove=True):
        # Patch the module's OS view, not os.name globally (Path remains native).
        fake_os = SimpleNamespace(name='nt', environ={**os.environ, 'SystemRoot': str(self.root)})
        with patch.object(shortcuts, 'os', fake_os), patch.object(
            shortcuts.subprocess, 'run', return_value=subprocess.CompletedProcess([], code)
        ) as run:
            try:
                return shortcuts.manage(self.target / 'KitAIDemo.exe', remove=remove, desktop=True)
            finally:
                self.assertEqual(run.call_args.kwargs['env']['KIT_DEMO_ACTION'], 'remove' if remove else 'create')

    def test_foreign_skip_allows_uninstall_then_reinstall(self):
        result = uninstall(self.target, remove_shortcuts=lambda: self.manage(3))
        self.assertTrue(result.foreign_shortcuts_preserved)
        self.assertFalse(result.cleanup_pending or result.shortcuts_pending)
        self.assertFalse(removal_pending(self.target))
        self.assertFalse(self.target.exists())
        install(self.bundle, self.target, self.manifest)
        self.assertTrue(self.target.exists())
        self.assertTrue(self.manage(3, remove=False))
        self.assertEqual(self.foreign.read_bytes(), b'foreign synthetic link')

    def test_actual_failure_keeps_journal_until_retry(self):
        result = uninstall(self.target, remove_shortcuts=lambda: self.manage(2))
        self.assertTrue(result.shortcuts_pending)
        self.assertFalse(result.foreign_shortcuts_preserved)
        self.assertTrue(removal_pending(self.target))
        with self.assertRaises(ValueError):
            install(self.bundle, self.target, self.manifest)
        result = uninstall(self.target, remove_shortcuts=lambda: self.manage(3))
        self.assertTrue(result.foreign_shortcuts_preserved)
        self.assertFalse(result.shortcuts_pending or removal_pending(self.target))
        install(self.bundle, self.target, self.manifest)
        self.assertEqual(self.foreign.read_bytes(), b'foreign synthetic link')

    def test_success_and_unexpected_failure_not_confused_with_warning(self):
        self.assertFalse(self.manage(0))
        for code in (1, 2, 4, -1):
            with self.subTest(code=code), self.assertRaises(OSError):
                self.manage(code)

    def test_script_failure_has_priority_over_foreign_warning(self):
        # Structural check only: PowerShell/COM is not executed here.
        self.assertIn('$foreign = $true\n            continue', shortcuts._SCRIPT)
        self.assertLess(shortcuts._SCRIPT.index('if ($failed) { exit 2 }'),
                        shortcuts._SCRIPT.index('if ($foreign) { exit 3 }'))
