#!/usr/bin/env python3
"""Installed-path contracts; fixtures are not an ohpm install or compilation."""
import hashlib
import importlib.util
from pathlib import Path, PurePosixPath, PureWindowsPath
import tempfile
import unittest
from unittest.mock import patch


HELPER = Path(__file__).resolve().parents[1] / 'prepare-forks.py'
SPEC = importlib.util.spec_from_file_location('prepare_forks', HELPER)
FORKS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FORKS)
PAYLOAD = b'Pinned native target fixture, not ArkTS.\n'
PACKAGE = 'webview_flutter_ohos'
TARGET = 'src/main/ets/Target.ets'
ENTRIES = {PACKAGE: {'nativePackage': PACKAGE, 'nativeSubdir': 'ohos',
                     'targets': {'ohos/' + TARGET: {
                         'afterSha256': hashlib.sha256(PAYLOAD).hexdigest()}}}}

class ManifestOrder(unittest.TestCase):
    def sha_for(self, names, flavour):
        # Real file I/O on the current host; vary only the module's legacy
        # interpretation of each manifest path, never the fixture filesystem.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in names:
                file = root / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(name.encode())
            with patch.object(FORKS, 'Path', flavour):
                rows, digest = FORKS.tree(root)
        return [r['path'] for r in rows], digest

    def test_mixed_case_has_the_same_order_in_both_host_flavours(self):
        names = ['a.txt', 'B.txt']
        posix = self.sha_for(names, PurePosixPath)
        self.assertEqual(posix[0], ['B.txt', 'a.txt'])
        self.assertEqual(self.sha_for(list(reversed(names)), PureWindowsPath), posix)

    def test_nested_paths_keep_the_existing_posix_component_order(self):
        # Sorting whole strings would silently change existing Linux manifests.
        names = ['dir.ets', 'dir/data']
        for flavour in [PurePosixPath, PureWindowsPath]:
            with self.subTest(flavour=flavour):
                self.assertEqual(self.sha_for(names, flavour)[0], ['dir/data', 'dir.ets'])


class InstalledPaths(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='installed-fork-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.project = self.root / 'ohos'
        (self.project / 'entry').mkdir(parents=True)

    def package(self, path, payload=PAYLOAD):
        (path / TARGET).parent.mkdir(parents=True)
        (path / TARGET).write_bytes(payload)
        (path / 'oh-package.json5').write_text('{"name":"' + PACKAGE + '"}')
        return path

    def verify(self):
        return FORKS.verify_installed(self.project, ENTRIES)

    def test_project_level_install_is_selected(self):
        native = self.package(self.project / 'oh_modules' / PACKAGE)
        self.assertEqual(self.verify()[0]['target'], str(native / TARGET))

    def test_module_alias_resolves_to_ohpm_store(self):
        native = self.package(self.project / 'oh_modules/.ohpm/pinned/oh_modules' / PACKAGE)
        alias = self.project / 'entry/oh_modules' / PACKAGE
        alias.parent.mkdir(parents=True)
        alias.symlink_to(native, target_is_directory=True)
        self.assertEqual(self.verify()[0]['target'], str(native / TARGET))

    def test_first_alias_cannot_be_bypassed_by_a_matching_copy(self):
        selected = self.package(self.project / 'entry/oh_modules' / PACKAGE, b'old native code')
        self.package(self.project / 'oh_modules' / PACKAGE)
        with self.assertRaisesRegex(ValueError, 'installed native target SHA256 mismatch') as caught:
            self.verify()
        self.assertIn(str(selected / TARGET), str(caught.exception))

    def test_dangling_alias_does_not_hide_parent_install(self):
        alias = self.project / 'entry/oh_modules' / PACKAGE
        alias.parent.mkdir(parents=True)
        alias.symlink_to(self.root / 'missing', target_is_directory=True)
        native = self.package(self.project / 'oh_modules' / PACKAGE)
        self.assertEqual(self.verify()[0]['target'], str(native / TARGET))

    def test_missing_install_explains_search_and_remedy(self):
        with self.assertRaisesRegex(ValueError, 'native plugin was not installed') as caught:
            self.verify()
        self.assertIn('ohpm install', str(caught.exception))
        self.assertIn(str(self.project / 'entry/oh_modules' / PACKAGE), str(caught.exception))

    def test_unavailable_selected_target_is_not_another_version(self):
        selected = self.package(self.project / 'entry/oh_modules' / PACKAGE)
        (selected / TARGET).unlink()
        self.package(self.project / 'oh_modules' / PACKAGE)
        with self.assertRaisesRegex(ValueError, 'installed native target unavailable') as caught:
            self.verify()
        self.assertIn(str(selected), str(caught.exception))


if __name__ == '__main__':
    unittest.main(verbosity=2)
