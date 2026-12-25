#!/usr/bin/env python3
"""Synthetic checker tests only; no Dart, SQLite, Android or timing claims."""
import hashlib
import json
import tempfile
import importlib.util
import unittest

from pathlib import Path
spec=importlib.util.spec_from_file_location("proof",Path(__file__).with_name("check-results.py"))
proof=importlib.util.module_from_spec(spec)
spec.loader.exec_module(proof)

def sample():
    report={
        "contract":"android-native-v1","verdict":"verified","platform":"android","abi":"android_x64",
        "sqlite_version":"3.54.1","sqlite_loaded_location":"apk_direct","sqlite_loaded_name":"libsqlite3.so","sqlite_loaded_own_package":True,
        "sqlite_source_id":"synthetic-source-id-for-checker-only","sqlite_compile_options_sha256":"3"*64,
        "turns":12,"description_utf8":462000,"nodes":25,"distinct_inspections":12,"distinct_request_bodies":12,
        "historic_round_trips":12,"warmups":2,"tree_nodes":25,"exact_fields_compared":12,"tree_checks":9,
        "model_calls":12,"network_attempts":0,
        "sqlite_json1_verified":True,"all_tree_sample_hashes_match":True,"physical_rows_unchanged":True,
        "usage_unchanged":True,"model_events_only":True,"debug_emulator_timing_only":True,"synthetic_fixture_deleted":True,
        "tree_expected_sha256":"4"*64,"logical_tree_sha256":"5"*64,
        "physical_before_sha256":"6"*64,"physical_after_sha256":"6"*64,
        "usage_before_sha256":"7"*64,"usage_after_sha256":"7"*64,
        "inspection_node_extra_bytes":[1400000]*12,"inspection_node_extra_total":16800000,
        "db_bytes_before":19484672,"db_bytes_after":19484672,"db_pages_before":4757,"db_pages_after":4757,"db_page_size":4096,
        "tree_samples_us":[8,6,5,4,7,10,9],"tree_median_us":7,
    }
    native={"sqlite_apk_entry":"lib/x86_64/libsqlite3.so","sqlite_elf_x86_64_verified":True,
            "sqlite_locked_download_sha256":proof.ASSET_SHA,"sqlite_apk_library_sha256":"a"*64,
            "sqlite_apk_library_bytes":20000}
    return report,native

class Gate(unittest.TestCase):
    def setUp(self):
        self.r,self.n=sample()
    def bad(self,key,value,native=False):
        (self.n if native else self.r)[key]=value
        with self.assertRaises((proof.Inconclusive,KeyError,TypeError)):proof.verify_payload(self.r,self.n)
    def test_synthetic_positive(self):self.assertIs(proof.verify_payload(self.r,self.n),self.r)
    def test_no_linux_duplicate(self):self.bad("platform","linux")
    def test_wrong_abi(self):self.bad("abi","linux_x64")
    def test_system_library_not_actual_apk(self):self.bad("sqlite_loaded_location","unverified")
    def test_other_package_not_own_apk(self):self.bad("sqlite_loaded_own_package",False)
    def test_native_library_wrong(self):self.bad("sqlite_loaded_name","libsqlite.so")
    def test_native_elf_wrong(self):self.bad("sqlite_elf_x86_64_verified",False,True)
    def test_lock_asset_wrong(self):self.bad("sqlite_locked_download_sha256","b"*64,True)
    def test_wrong_sqlite_version(self):self.bad("sqlite_version","3.45.0")
    def test_wrong_nodes(self):self.bad("nodes",24)
    def test_wrong_fields(self):self.bad("exact_fields_compared",11)
    def test_incomplete_tree_checks(self):self.bad("tree_checks",8)
    def test_changed_rows(self):self.bad("physical_after_sha256","9"*64)
    def test_changed_usage(self):self.bad("usage_after_sha256","9"*64)
    def test_file_size_change(self):self.bad("db_bytes_after",123)
    def test_incomplete_timing(self):self.bad("tree_samples_us",[1]*6)
    def test_fake_median(self):self.bad("tree_median_us",100)
    def test_no_cleanup(self):self.bad("synthetic_fixture_deleted",False)
    def test_network_attempt(self):self.bad("network_attempts",1)
    def test_inconclusive_not_green(self):self.bad("verdict","inconclusive")

class CompleteReceipt(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="retro4223-gate-")
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        boot={"serial":"emulator-5554","boot_completed":"1","api":"33","abi":"x86_64","fingerprint":"synthetic-fixture-fingerprint"}
        hashes={n:"a"*64 for n in ("main.dart","benchmark.dart","t24_engine_harness.dart")}
        common={
          "harness.txt":"b"*40,
          "harness-sha256.txt":"\n".join(f"{h}  harness/ci/retro4223/{n}" for n,h in hashes.items()),
          "kvm-provisioning.txt":"provisioning=added_only_kvm\nrunner_uid=1001\nrunner_gid=1001\noriginal_groups=4,100,1001\nexpected_groups=4,100,993,1001\ndevice_identity_mode_unchanged=7:641:a:e8:0:993:660",
          "prebuild-context.txt":"uid=1001\ngid=1001\ngroups=4,100,993,1001\ndevice=7:641:a:e8:0:993:660",
          "prebuild-completed.txt":"prebuild_verified",
          "emulator-context.txt":"uid=1001\ngid=1001\ngroups=4,100,993,1001\ndevice=7:641:a:e8:0:993:660\ncheck=after_exec\nlaunched_executable=emulator\nlaunched_process_verified_uid=1001\nlaunched_process_verified_gid=1001\nlaunched_process_groups=4,100,993,1001\ncheck=after_boot\nlaunched_executable=qemu/linux-x86_64/qemu-system-x86_64-headless\nlaunched_process_verified_uid=1001\nlaunched_process_verified_gid=1001\nlaunched_process_groups=4,100,993,1001",
          "boot-progress.txt":"\n".join(proof.PHASES),
          "benchmark-completed.txt":"same_emulator_pair_completed",
          "benchmark-order.txt":"base\nfixed",
          "prebuild-accel.txt":"KVM (version 12) is installed and usable.",
          "accel.txt":"KVM (version 12) is installed and usable.",
          "system-image.txt":"Pkg.Revision=2\nAndroidVersion.ApiLevel=33\nSystemImage.Abi=x86_64",
          "boot-platform.txt":"\n".join(f"{k}={v}" for k,v in boot.items()),
          "guest-memtotal.txt":"MemTotal: 3950000 kB",
          "aapt2.txt":"Android Asset Packaging Tool (aapt) 2.20-15087165",
          "scoped-aapt2.txt":"Android Asset Packaging Tool (aapt) 2.20-15087165"
        }
        for n,v in common.items():(self.root/n).write_text(v+"\n")
        for kind,(source,tree) in proof.SOURCES.items():
            build=self.root/("build-"+kind);build.mkdir()
            directory=self.root/kind;directory.mkdir()
            for n,v in {"source.txt":source,"source-tree.txt":tree,
                        "sqlite3-lock.txt":"version=3.9.1\npackage_sha256="+proof.LOCK_SHA,
                        "source-launcher.txt":f"package={proof.PACKAGE}\nlauncher={proof.LAUNCHER}\ntarget={proof.PACKAGE}.MainActivity",
                        "fixture-sha256.txt":"\n".join(f"{h}  {n}" for n,h in hashes.items()),
                        "pubspec-lock-sha256.txt":"c"*64,"apk-sha256.txt":("d" if kind=="base" else "e")*64}.items():
                (build/n).write_text(v+"\n")
            report,native=sample()
            if kind=="fixed":
                report["physical_before_sha256"]=report["physical_after_sha256"]="f"*64
                # A slower candidate is still a correctness/measurement result.
                report["tree_samples_us"]=[18,16,15,14,17,20,19];report["tree_median_us"]=17
            (directory/"result.json").write_text(json.dumps(report))
            # Synthetic parser receipt, not Android execution. Same structural
            # AAPT2 format as a genuinely compiled test APK; separate parser
            # tests build actual inert APKs using official SDK.
            ns="http://schemas.android.com/apk/res/android:"
            tree=f'''  E: manifest (line=1)
    A: package="{proof.PACKAGE}"
      E: application (line=2)
          E: activity (line=3)
            A: {ns}name(0x01010003)=".MainActivity"
            A: {ns}exported(0x01010010)=true
          E: activity-alias (line=4)
            A: {ns}name(0x01010003)=".LauncherMist"
            A: {ns}enabled(0x0101000e)=true
            A: {ns}exported(0x01010010)=true
            A: {ns}targetActivity(0x01010202)=".MainActivity"
              E: intent-filter (line=5)
                  E: action (line=5)
                    A: {ns}name(0x01010003)="{proof.MAIN}"
                  E: category (line=5)
                    A: {ns}name(0x01010003)="{proof.LAUNCHER_CATEGORY}"
'''
            compiled=proof.manifest_identity(tree)
            (directory/"apk-manifest.xmltree").write_text(tree)
            (directory/"apk-package.txt").write_text("".join(f"{k}={v}\n" for k,v in compiled.items()))
            (directory/"pm-resolve.txt").write_text(f"priority=0 match=0x108000 isDefault=false\n{proof.PACKAGE}/.LauncherMist\n")
            (directory/"pm-uids.txt").write_text(f"package:{proof.PACKAGE} uid:10123\n")
            (directory/"am-start.txt").write_text(f"Starting: Intent {{ act={proof.MAIN} cat=[{proof.LAUNCHER_CATEGORY}] cmp={proof.PACKAGE}/.LauncherMist }}\nStatus: ok\nLaunchState: COLD\nActivity: {proof.PACKAGE}/.MainActivity\nComplete\n")
            (directory/"native-markers.txt").write_text("RETRO4223|start|android-native-v1\nRETRO4223|result|"+json.dumps(report)+"\n")
            (directory/"install.txt").write_text("Performing Streamed Install\nSuccess\n")
            (directory/"uninstall.txt").write_text("Success\n")
            native.update(compiled_launcher=compiled,apk_manifest_sha256=hashlib.sha256((directory/"apk-manifest.xmltree").read_bytes()).hexdigest(),
                launch_component=proof.PACKAGE+"/"+proof.TARGET,
                variant=kind,source=source,platform=boot,serial="emulator-5554",
                package=proof.PACKAGE,activity=proof.LAUNCHER,installed_launcher_resolved=True,
                app_uid=10123,app_pid=1234 if kind=="base" else 4321,
                install_success=True,launch_success=True,result_marker_observed=True,synthetic_apk_uninstalled=True,
                start_marker="RETRO4223|start|android-native-v1",apk_sha256=("d" if kind=="base" else "e")*64,
                result_sha256=hashlib.sha256((directory/"result.json").read_bytes()).hexdigest())
            (directory/"native.json").write_text(json.dumps(native))
    def check(self):return proof.assess(self.root,"b"*40)
    def modify_report(self,kind,key,value):
        p=self.root/kind/"result.json";d=json.loads(p.read_text());d[key]=value;p.write_text(json.dumps(d))
        (self.root/kind/"native-markers.txt").write_text("RETRO4223|start|android-native-v1\nRETRO4223|result|"+json.dumps(d)+"\n")
        n=self.root/kind/"native.json";d=json.loads(n.read_text());d["result_sha256"]=hashlib.sha256(p.read_bytes()).hexdigest();n.write_text(json.dumps(d))
    def fail(self):
        with self.assertRaises((ValueError,OSError,KeyError,TypeError)):self.check()
    def test_complete_synthetic_receipts_even_slower(self):
        r=self.check()
        self.assertEqual(r["status"],"same_emulator_android_tree_correctness_verified")
        self.assertLess(r["median_ratio_base_over_fixed"],1)
    def test_missing_actual_result(self):
        (self.root/"fixed/result.json").unlink();self.fail()
    def test_missing_after_boot(self):
        p=self.root/"emulator-context.txt";p.write_text(p.read_text().split("check=after_boot")[0]);self.fail()
    def test_wrong_normalized_tree(self):
        self.modify_report("fixed","logical_tree_sha256","9"*64);self.fail()
    def test_wrong_library_across_runs(self):
        p=self.root/"fixed/native.json";d=json.loads(p.read_text());d["sqlite_apk_library_sha256"]="9"*64;p.write_text(json.dumps(d));self.fail()
    def test_wrong_launcher(self):
        p=self.root/"fixed/native.json";d=json.loads(p.read_text());d["installed_launcher_resolved"]=False;p.write_text(json.dumps(d));self.fail()
    def test_missing_compiled_manifest(self):
        (self.root/"fixed/apk-manifest.xmltree").unlink();self.fail()
    def test_disabled_packaged_alias(self):
        p=self.root/"fixed/apk-manifest.xmltree";p.write_text(p.read_text().replace("enabled(0x0101000e)=true","enabled(0x0101000e)=false"));self.fail()
    def test_wrong_installed_uid(self):
        p=self.root/"fixed/pm-uids.txt";p.write_text(p.read_text().replace("10123","10199"));self.fail()
    def test_wrong_started_alias(self):
        p=self.root/"fixed/am-start.txt";p.write_text(p.read_text().replace("cmp="+proof.PACKAGE+"/.LauncherMist","cmp="+proof.PACKAGE+"/.MainActivity"));self.fail()
    def test_marker_does_not_independently_match_result(self):
        p=self.root/"fixed/native-markers.txt";p.write_text(p.read_text().replace('"nodes": 25','"nodes": 24'));self.fail()
    def test_install_without_actual_success(self):
        (self.root/"fixed/install.txt").write_text("Performing Streamed Install\n");self.fail()
    def test_wrong_compiled_parser_tool(self):
        (self.root/"scoped-aapt2.txt").write_text("Unexpected AAPT2 version\n");self.fail()
    def test_wrong_order(self):
        (self.root/"benchmark-order.txt").write_text("fixed\nbase\n");self.fail()
    def test_wrong_package_lock(self):
        (self.root/"build-fixed/sqlite3-lock.txt").write_text("version=3.9.2\npackage_sha256="+proof.LOCK_SHA);self.fail()

if __name__=="__main__":unittest.main(verbosity=2)
