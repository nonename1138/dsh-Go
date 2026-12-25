#!/usr/bin/env python3
"""Synthetic path-resolution tests only. Never start adb/emulator or touch runner groups."""
import pathlib
import subprocess
import tempfile
import unittest

HELPER = pathlib.Path(__file__).with_name("android-toolchain.sh").resolve()
SHELL = r'''
set -euo pipefail
source "$1"
android_sdk_init
android_sdk_runtime_tools
android_sdk_activate_path "$PATH"
android_sdk_receipt
printf 'manager=%s\nadb-version=%s\naapt-version=%s\n' \
  "$("$sdkmanager_path" --sdk_root="$ANDROID_HOME" --list_installed)" \
  "$("$adb_path" version)" "$("$aapt_path" version)"
printf 'child=%s\n' "$(/bin/bash -c '"$1" version' _ "$adb_path")"
printf 'python=%s\n' "$(/usr/bin/python3 -c 'import subprocess; print(subprocess.check_output(["adb","version"],text=True).strip())')"
'''

class ToolchainPaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="retro3706-path-")
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.sdk = self.root / "SDK with spaces"
        self.java = self.root / "JDK with spaces"
        self.shadow = self.root / "shadow"
        # Synthetic executables record which paths resolve; no emulator behavior.
        self.exe(self.java / "bin/java", "test-java")
        self.pair("19.0")
        self.pair("24.0")
        self.pair("latest")
        self.package("platform-tools", "37.0.3", "adb")
        self.package("emulator", "37.3.10", "emulator")
        self.package("build-tools/9.0.0", "9.0.0", "aapt")
        self.package("build-tools/37.0.0", "37.0.0", "aapt")
        for name in ("adb","sdkmanager","avdmanager","emulator","aapt"):
            self.exe(self.shadow / name, "WRONG-PATH-" + name)

    def exe(self, path, marker):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nprintf '%s\\n' '" + marker + "'\n", encoding="utf8")
        path.chmod(0o700)
        return path

    def package(self, relative, revision, name):
        self.exe(self.sdk / relative / name, "test-" + name + "-" + revision)
        (self.sdk / relative / "source.properties").write_text("Pkg.Revision=" + revision + "\n")

    def pair(self, version):
        for exe in ("sdkmanager","avdmanager"):
            self.exe(self.sdk / "cmdline-tools" / version / "bin" / exe, "test-" + exe + "-" + version)
        (self.sdk / "cmdline-tools" / version / "source.properties").write_text("Pkg.Revision=" + version + "\n")

    def call(self, path="/usr/bin:/bin", **env_changes):
        env = {"PATH": path, "LC_ALL": "C", "HOME": str(self.root),
               "ANDROID_HOME": str(self.sdk), "ANDROID_SDK_ROOT": str(self.sdk),
               "JAVA_HOME": str(self.java)}
        env.update(env_changes)
        return subprocess.run(["/bin/bash","--noprofile","--norc","-c",SHELL,"_",str(HELPER)],
                              env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=10)

    def assert_pass(self, p):
        self.assertEqual(p.returncode,0,p.stdout)
        for line in ("adb-version=test-adb-37.0.3",
                     "child=test-adb-37.0.3","python=test-adb-37.0.3",
                     "aapt-version=test-aapt-37.0.0"):
            self.assertIn(line,p.stdout)
        self.assertNotIn("WRONG-PATH",p.stdout)

    def test_stripped_path_and_spaces(self):
        # Reproduce the failing precondition: parent PATH has no SDK bins.
        self.assert_pass(self.call())

    def test_shadow_path_never_used(self):
        self.assert_pass(self.call(str(self.shadow) + ":/usr/bin:/bin"))

    def test_latest_pair(self):
        p = self.call()
        self.assert_pass(p)
        self.assertIn("manager=test-sdkmanager-latest",p.stdout)

    def test_highest_matching_versioned_pair_when_no_latest(self):
        (self.sdk / "cmdline-tools/latest").rename(self.sdk / "cmdline-tools/displaced")
        p = self.call()
        self.assert_pass(p)
        self.assertIn("manager=test-sdkmanager-24.0",p.stdout)

    def test_latest_symlink_inside_same_root(self):
        (self.sdk / "cmdline-tools/latest").rename(self.sdk / "cmdline-tools/displaced")
        (self.sdk / "cmdline-tools/latest").symlink_to("24.0",target_is_directory=True)
        p = self.call()
        self.assert_pass(p)
        self.assertIn("manager=test-sdkmanager-24.0",p.stdout)

    def assert_blocked(self,p,reason):
        self.assertNotEqual(p.returncode,0,p.stdout)
        self.assertIn(reason,p.stdout)
        self.assertNotIn("python=",p.stdout)
        self.assertNotIn("WRONG-PATH",p.stdout)

    def test_missing_adb_no_shadow_fallback(self):
        (self.sdk / "platform-tools/adb").unlink()
        self.assert_blocked(self.call(str(self.shadow) + ":/usr/bin:/bin"),"required executable missing")

    def test_missing_avdmanager_no_shadow_fallback(self):
        for version in ("latest","19.0","24.0"):
            (self.sdk / "cmdline-tools" / version / "bin/avdmanager").unlink()
        self.assert_blocked(self.call(str(self.shadow) + ":/usr/bin:/bin"),"matching sdkmanager/avdmanager pair absent")

    def test_missing_emulator(self):
        (self.sdk / "emulator/emulator").unlink()
        self.assert_blocked(self.call(),"required executable missing")

    def test_missing_aapt(self):
        for version in ("9.0.0","37.0.0"):
            (self.sdk / "build-tools" / version / "aapt").unlink()
        self.assert_blocked(self.call(),"installed build-tools/aapt absent")

    def test_deprecated_root_disagree(self):
        self.assert_blocked(self.call(ANDROID_SDK_ROOT=str(self.shadow)),"ANDROID_HOME and ANDROID_SDK_ROOT differ")

    def test_executable_symlink_outside_sdk(self):
        (self.sdk / "platform-tools/adb").unlink()
        (self.sdk / "platform-tools/adb").symlink_to(self.shadow / "adb")
        self.assert_blocked(self.call(),"executable resolves outside SDK root")

    def test_missing_metadata(self):
        (self.sdk / "emulator/source.properties").unlink()
        self.assert_blocked(self.call(),"installed Android package metadata missing")

    def test_missing_java(self):
        self.assert_blocked(self.call(JAVA_HOME=str(self.shadow)),"JAVA_HOME/bin/java missing")

if __name__ == "__main__":
    unittest.main(verbosity=2)
