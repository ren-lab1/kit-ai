"""Synthetic payload tests, not execution of Windows installer or PyInstaller."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'installer'))
from install_backend import install, manifest_for, uninstall


class InstallerBackend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bundle = self.root/'payload'
        self.bundle.mkdir()
        (self.bundle/'KitAIDemo.exe').write_bytes(b'SYNTHETIC NOT AN EXE')
        (self.bundle/'asset.txt').write_text('resource')
        self.target = self.root/'Programs'/'Kit AI Demo'
        self.manifest = manifest_for(self.bundle)
    def test_install_progress_and_uninstall_preserve_profile(self):
        events=[]
        profile=self.root/'Kit AI'/'demo'/'rc3'
        profile.mkdir(parents=True)
        (profile/'history.db').write_bytes(b'user data')
        install(self.bundle,self.target,self.manifest,progress=lambda n,total:events.append((n,total)))
        self.assertEqual(events[-1][0],events[-1][1])
        self.assertEqual((self.target/'asset.txt').read_text(),'resource')
        with self.assertRaises(FileExistsError):
            install(self.bundle,self.target,self.manifest)
        uninstall(self.target)
        self.assertFalse(self.target.exists())
        self.assertEqual((profile/'history.db').read_bytes(),b'user data')
    def test_cancel_rolls_back(self):
        with self.assertRaises(InterruptedError):
            install(self.bundle,self.target,self.manifest,cancelled=lambda:True)
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.target.parent.iterdir()),[])
    def test_corruption_and_traversal_rejected(self):
        (self.bundle/'asset.txt').write_text('tampered')
        with self.assertRaises(ValueError):
            install(self.bundle,self.target,self.manifest)
        self.assertFalse(self.target.exists())
        self.manifest['files'][0]['path']='../outside'
        with self.assertRaises(ValueError):
            install(self.bundle,self.target,self.manifest)
        self.assertFalse((self.root/'outside').exists())
    def test_uninstall_refuses_foreign_files(self):
        install(self.bundle,self.target,self.manifest)
        (self.target/'user.txt').write_text('keep')
        with self.assertRaises(ValueError):
            uninstall(self.target)
        self.assertEqual((self.target/'user.txt').read_text(),'keep')
