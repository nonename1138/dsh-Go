#!/usr/bin/env python3
"""Synthetic manifest/loader result checks, no host package or emulator changes."""
import hashlib
import pathlib
import tempfile
import unittest

import emulator_runtime_deps as deps

TRACE_OK = """\tlinux-vdso.so.1 (0x00007ffd095e0000)
\tlibc.so.6 => /usr/lib/x86_64-linux-gnu/libc.so.6 (0x00007f82de000000)
\t/lib64/ld-linux-x86-64.so.2 (0x00007f82df000000)"""

class RuntimePlanner(unittest.TestCase):
    def test_actual_missing_pulse_line(self):
        absent, paths, errors=deps.parse_trace(TRACE_OK+"\n\tlibpulse.so.0 => not found\n",0)
        self.assertEqual(absent,["libpulse.so.0"])
        self.assertIn("/usr/lib/x86_64-linux-gnu/libc.so.6",paths)
        self.assertEqual(errors,[])
        self.assertEqual(deps.package_plan(absent),["libpulse0"])

    def test_no_missing_no_packages(self):
        missing, _, errors=deps.parse_trace(TRACE_OK,0)
        self.assertEqual(missing,[])
        self.assertEqual(errors,[])
        self.assertEqual(deps.package_plan(missing),[])

    def test_deduplicated_same_package(self):
        self.assertEqual(deps.package_plan(["libnspr4.so","libplc4.so","libpulse.so.0","libplds4.so","libpulse.so.0"]),
                         ["libnspr4","libpulse0"])

    def test_noble_t64_package_mapping(self):
        self.assertEqual(deps.package_plan(["libpng16.so.16"]),["libpng16-16t64"])

    def test_unknown_soname_fails_closed(self):
        with self.assertRaisesRegex(deps.Blocked,"unknown or core"):
            deps.package_plan(["libpulse.so.0","libnotreviewed.so.9"])

    def test_base_loader_not_replaced(self):
        with self.assertRaisesRegex(deps.Blocked,"unknown or core"):
            deps.package_plan(["ld-linux-x86-64.so.2"])

    def test_optional_tiff_not_installed(self):
        with self.assertRaisesRegex(deps.Blocked,"unknown or core"):
            deps.package_plan(["libtiff.so.5"])

    def test_abi_version_not_treated_as_package(self):
        missing,_,errors=deps.parse_trace(TRACE_OK+"\n/usr/lib/libc.so.6: version `GLIBC_9.9' not found",0)
        self.assertEqual(missing,[])
        self.assertTrue(errors)

    def test_exit_error_not_ignored(self):
        _,_,errors=deps.parse_trace(TRACE_OK+"\nlibpulse.so.0 => not found",1)
        self.assertTrue(errors)

    def test_malformed_trace_no_success(self):
        self.assertTrue(deps.parse_trace("ldd: not a dynamic executable",0)[2])

class AptPolicyGate(unittest.TestCase):
    def policy(self,candidate="1:16.1-2ubuntu10.1",origin="https://security.ubuntu.com/ubuntu noble-security/main amd64 Packages"):
        return f"""libpulse0:
  Installed: (none)
  Candidate: {candidate}
  Version table:
     {candidate} 500
        500 {origin}
     1:16.1-2ubuntu10 500
        500 https://archive.ubuntu.com/ubuntu noble/main amd64 Packages
"""
    def test_exact_signed_candidate(self):
        self.assertEqual(deps.approved_candidate(self.policy()),"1:16.1-2ubuntu10.1")
    def test_foreign_candidate_even_if_older_official_present(self):
        with self.assertRaisesRegex(deps.Blocked,"not exclusively"):
            deps.approved_candidate(self.policy(origin="https://repo.example.invalid noble/main amd64 Packages"))
    def test_mixed_same_version_sources_rejected(self):
        policy=self.policy().replace("     1:16.1-2ubuntu10 500","        500 https://repo.example.invalid noble/main amd64 Packages\n     1:16.1-2ubuntu10 500")
        with self.assertRaisesRegex(deps.Blocked,"not exclusively"):
            deps.approved_candidate(policy)
    def test_no_candidate(self):
        with self.assertRaisesRegex(deps.Blocked,"no valid"):
            deps.approved_candidate("Candidate: (none)\n")
    def test_local_only_candidate(self):
        with self.assertRaisesRegex(deps.Blocked,"not exclusively"):
            deps.approved_candidate(self.policy(origin="/var/lib/dpkg/status"))

class ManifestGate(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="retro3706-deps-")
        self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)/"sdk"
        (self.root/"lib64").mkdir(parents=True)
        (self.root/"source.properties").write_text("Pkg.Revision=37.3.10\nPkg.BuildId=16970787\n")
        raw=b"\x7fELFsynthetic bytes, never execute"
        self.elf=self.root/"lib64/test"
        self.elf.write_bytes(raw)
        self.manifest={"sdk_revision":"37.3.10","build_id":"16970787",
                       "files":{"lib64/test":{"sha256":hashlib.sha256(raw).hexdigest(),"size":len(raw)}},
                       "diagnostic_library_dirs":["lib64"],"trace_roots":["lib64/test"]}

    def test_exact_manifest_bytes(self):
        _,verified,dirs,roots=deps.verify_manifest(self.root,self.manifest)
        self.assertIn(self.elf,verified)
        self.assertEqual(roots,[("lib64/test",self.elf)])
        self.assertEqual(dirs,[str(self.root/"lib64")])

    def test_tampered_elf_bytes(self):
        raw=self.elf.read_bytes()
        self.elf.write_bytes(raw[:-1]+b"X")
        with self.assertRaisesRegex(deps.Blocked,"hash mismatch"):
            deps.verify_manifest(self.root,self.manifest)

    def test_unverified_library_in_search_directory(self):
        (self.root/"lib64/unverified.so").write_bytes(b"\x7fELFunknown")
        with self.assertRaisesRegex(deps.Blocked,"unverified SDK loader candidate"):
            deps.verify_manifest(self.root,self.manifest)

    def test_archive_revision_mismatch(self):
        (self.root/"source.properties").write_text("Pkg.Revision=37.4.5\nPkg.BuildId=16970787\n")
        with self.assertRaisesRegex(deps.Blocked,"revision/build differs"):
            deps.verify_manifest(self.root,self.manifest)

    def test_escape_manifest_symlink(self):
        outside=self.root.parent/"outside"
        self.elf.rename(outside)
        self.elf.symlink_to(outside)
        with self.assertRaisesRegex(deps.Blocked,"escaped verified root"):
            deps.verify_manifest(self.root,self.manifest)

    def test_escape_extra_loader_symlink(self):
        outside=self.root.parent/"outside"
        outside.write_bytes(b"\x7fELFunknown")
        (self.root/"lib64/unverified.so").symlink_to(outside)
        with self.assertRaisesRegex(deps.Blocked,"escaped verified root"):
            deps.verify_manifest(self.root,self.manifest)

if __name__=="__main__":
    unittest.main(verbosity=2)
