#!/usr/bin/env python3
"""Synthetic contract tests: no Android device, adb, root or app calls."""
import importlib.util
import json
import pathlib
import subprocess
import tempfile
import unittest

HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("checker",HERE/"check-picker-result.py")
checker=importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)
HARNESS="a"*40
FINGERPRINT="generic/android33/test-fingerprint"
APP="io.github.ccch1mneyyy.dsh_app"
ACTIVITY=APP+".MainActivity"
UID=10123
PICKER="com.android.providers.media.module/com.android.providers.media.photopicker.PhotoPickerActivity"
DOCUMENTS="com.android.documentsui/com.android.documentsui.picker.PickActivity"

def fixture(root,variant):
    root.mkdir()
    source,tree=checker.SOURCES[variant]
    expected=checker.GET if variant=="base" else checker.PICK
    component=DOCUMENTS if variant=="base" else PICKER
    def item(case,result,cancel=False):
        result["result_marker"]=f"RETRO_PICKER|{case}|result|count={result['count']}|colors={result['colors']}"
        return {"case":case,"action":expected,"resolved_component":component,
                "visible_component":component,"native_start_uid":UID,
                "matching_start_count":1,"start_marker":f"RETRO_PICKER|{case}|start",
                ("cancel_result" if cancel else "result"):result}
    routed=[item(case,{"count":0,"colors":"none"},True) for case in ["multi","one","forum"]]
    selected=[] if variant=="base" else [item("multi",{"count":2,"colors":"red,blue"}),item("one",{"count":1,"colors":"red"})]
    report=dict(source=source,variant=variant,api=33,abi="x86_64",expected_app_action=expected,
                serial="emulator-5554",package=APP,activity=ACTIVITY,probe_contract="native-picker-v5",
                scope=checker.SCOPE,app_uid=UID,fingerprint=FINGERPRINT,os_visual_picker_resolution=PICKER,
                route=routed,selection=selected,route_status="verified",verdict="verified",
                app_visual_contract_met=(variant=="fixed"),baseline_legacy_action_observed=(variant=="base"),
                selection_status="verified" if variant=="fixed" else "not_requested_for_legacy_control")
    content={
        "source.txt":source,"source-tree.txt":tree,"harness.txt":HARNESS,
        "harness-sha256.txt":"synthetic shared fixture hash only",
        "probe-sha256.txt":checker.DART_SHA+"  lib/dev/retro_gallery_probe.dart",
        "apk-sha256.txt":"a"*64+"  app.apk","pubspec-lock-sha256.txt":"b"*64+"  pubspec.lock",
        "system-image.txt":"Pkg.Revision=2\nAndroidVersion.ApiLevel=33\nSystemImage.Abi=x86_64",
        "kvm-provisioning.txt":"provisioning=added_only_kvm\nrunner_uid=1001\nrunner_gid=1001\noriginal_groups=4,100,1001\nexpected_groups=4,100,993,1001\ndevice_identity_mode_unchanged=7:641:a:e8:0:993:660",
        "prebuild-context.txt":"uid=1001\ngid=1001\ngroups=4,100,993,1001\ndevice=7:641:a:e8:0:993:660",
        "prebuild-completed.txt":"prebuild_verified", "prebuild-avds.txt":"retro3706",
        "prebuild-accel.txt":"accel:\n0\nKVM (version 12) is installed and usable.\naccel",
        "accel.txt":"accel:\n0\nKVM (version 12) is installed and usable.\naccel",
        "emulator-context.txt":"uid=1001\ngid=1001\ngroups=4,100,993,1001\ndevice=7:641:a:e8:0:993:660\n"
            "check=after_exec\nlaunched_executable=emulator\nlaunched_process_verified_uid=1001\nlaunched_process_verified_gid=1001\nlaunched_process_groups=4,100,993,1001\n"
            "check=after_boot\nlaunched_executable=qemu/linux-x86_64/qemu-system-x86_64-headless\nlaunched_process_verified_uid=1001\nlaunched_process_verified_gid=1001\nlaunched_process_groups=4,100,993,1001",
        "boot-progress.txt":"\n".join(checker.PHASES),
        "boot-platform.txt":"serial=emulator-5554\nboot_completed=1\napi=33\nabi=x86_64\nfingerprint="+FINGERPRINT,
        "apk-package.txt":"package="+APP+"\nactivity="+ACTIVITY,
        "install.txt":"Performing Streamed Install\nSuccess",
        "runner-image.txt":"ubuntu24\nsynthetic-matched-version",
        "sdk-tools.txt":"synthetic same SDK paths","emulator-version.txt":"synthetic same emulator",
        "flutter.txt":"synthetic same Flutter","java.txt":"synthetic same Java","aapt.txt":"synthetic same AAPT",
        "host-packages-installed.txt":"synthetic same libpulse package",
        "adb.txt":"Android Debug Bridge version 1.0.41\nVersion 37.0.3-16887417\nInstalled as /sdk/platform-tools/adb\nRunning on synthetic VM",
        "gradle.txt":"Gradle 9.3.1"
    }
    for k,v in content.items():(root/k).write_text(v+"\n")
    (root/"result.json").write_text(json.dumps(report))
    return report

class PositiveContract(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="retro3706-contract-")
        self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        self.fixed=self.root/"fixed"
        self.base=self.root/"base"
        self.report=fixture(self.fixed,"fixed")
        fixture(self.base,"base")
    def assess(self,variant="fixed"):
        path=self.fixed if variant=="fixed" else self.base
        return checker.assess(path,variant,checker.SOURCES[variant][0],33,HARNESS)
    def write(self):
        (self.fixed/"result.json").write_text(json.dumps(self.report))
    def negative(self,why):
        with self.assertRaises((checker.Inconclusive,KeyError,ValueError,OSError),msg=why):
            self.assess()
    def test_complete_base_fixed(self):
        self.assertFalse(self.assess("base")["app_visual_contract_met"])
        self.assertTrue(self.assess()["app_visual_contract_met"])
    def test_premature_eof_without_result(self):
        (self.fixed/"result.json").unlink()
        (self.fixed/"boot-progress.txt").write_text("after_exec\n")
        self.negative("successful child exit without actual result")
    def test_missing_result_even_if_all_phases_claimed(self):
        (self.fixed/"result.json").unlink()
        self.negative("missing JSON after claimed completion")
    def test_truncated_json(self):
        (self.fixed/"result.json").write_text('{"verdict":"verified",')
        self.negative("truncated JSON")
    def test_duplicate_json_key(self):
        (self.fixed/"result.json").write_text('{"verdict":"verified","verdict":"blocked"}')
        self.negative("duplicate key")
    def test_wrong_source(self):
        self.report["source"]=checker.SOURCES["base"][0];self.write();self.negative("wrong source")
    def test_wrong_api(self):
        self.report["api"]=36;self.write();self.negative("wrong API")
    def test_wrong_fingerprint(self):
        self.report["fingerprint"]="different";self.write();self.negative("fingerprint mismatch")
    def test_no_after_boot(self):
        p=self.fixed/"emulator-context.txt"
        p.write_text(p.read_text().split("check=after_boot")[0])
        self.negative("only after_exec")
    def test_no_actual_boot_property(self):
        p=self.fixed/"boot-platform.txt";p.write_text(p.read_text().replace("boot_completed=1","boot_completed=0"))
        self.negative("boot incomplete")
    def test_no_install(self):
        (self.fixed/"install.txt").write_text("Failure")
        self.negative("APK not installed")
    def test_route_missing_or_duplicate(self):
        self.report["route"][2]=self.report["route"][1];self.write();self.negative("duplicate route")
    def test_wrong_intent(self):
        self.report["route"][0]["action"]=checker.GET;self.write();self.negative("wrong fixed intent")
    def test_wrong_start_uid(self):
        self.report["route"][0]["native_start_uid"]=9999;self.write();self.negative("wrong app UID")
    def test_missing_start_marker(self):
        self.report["route"][0]["start_marker"]="wrong";self.write();self.negative("no fresh marker")
    def test_wrong_foreground(self):
        self.report["route"][0]["visible_component"]="com.android.settings/.Settings";self.write();self.negative("not actual picker")
    def test_uncancelled(self):
        self.report["route"][0]["cancel_result"]={"count":1,"colors":"red"};self.write();self.negative("cancel not zero")
    def test_missing_callback_marker(self):
        self.report["route"][0]["cancel_result"].pop("result_marker");self.write();self.negative("no actual callback marker")
    def test_selection_missing(self):
        self.report["selection"]=[];self.write();self.negative("missing actual selections")
    def test_wrong_returned_colors(self):
        self.report["selection"][0]["result"]["colors"]="red,red";self.write();self.negative("wrong decoded colors")
    def test_false_summary(self):
        self.report["app_visual_contract_met"]=False;self.write();self.negative("summary mismatch")
    def test_inconclusive_probe(self):
        self.report["verdict"]="blocked_or_failed";self.write();self.negative("inconclusive probe")
    def test_wrong_group_delta(self):
        p=self.fixed/"kvm-provisioning.txt";p.write_text(p.read_text().replace("expected_groups=4,100,993,1001","expected_groups=4,100,993,999,1001"))
        self.negative("group delta beyond dedicated KVM")
    def test_bad_legacy_baseline(self):
        p=self.base/"result.json";r=json.loads(p.read_text());r["app_visual_contract_met"]=True;p.write_text(json.dumps(r))
        with self.assertRaises(checker.Inconclusive):self.assess("base")
    def prepare_receipts(self):
        for root,variant in ((self.base,"base"),(self.fixed,"fixed")):
            (root/"verified-native-result.json").write_text(json.dumps(self.assess(variant)))
    def test_paired_positive(self):
        self.prepare_receipts()
        self.assertEqual(checker.paired(self.base,self.fixed,HARNESS)["status"],"paired_native_contract_verified")
    def test_pair_missing_gate_receipt(self):
        self.prepare_receipts();(self.fixed/"verified-native-result.json").unlink()
        with self.assertRaises(OSError):checker.paired(self.base,self.fixed,HARNESS)
    def test_pair_fixture_mismatch(self):
        self.prepare_receipts();(self.fixed/"harness-sha256.txt").write_text("different")
        with self.assertRaises(checker.Inconclusive):checker.paired(self.base,self.fixed,HARNESS)
    def test_pair_platform_mismatch(self):
        self.report["fingerprint"]="other-platform";self.write()
        p=self.fixed/"boot-platform.txt";p.write_text(p.read_text().replace(FINGERPRINT,"other-platform"))
        self.prepare_receipts()
        with self.assertRaises(checker.Inconclusive):checker.paired(self.base,self.fixed,HARNESS)

class StdinSealing(unittest.TestCase):
    def test_legacy_stdin_drain_false_green(self):
        # A benign stdin-reading child replicates the structural bug: Bash -s
        # feeds commands and child data from the same stream. Exit 0 is not proof.
        legacy="set -euo pipefail\nprintf 'after_exec\\n'\n/bin/cat >/dev/null\nprintf 'probe_completed\\n'\n"
        p=subprocess.run(["/bin/bash","-s"],input=legacy,text=True,capture_output=True,check=True)
        self.assertEqual(p.stdout,"after_exec\n")
    def test_file_backed_scope_preserves_completion(self):
        with tempfile.TemporaryDirectory(prefix="retro3706-stdin-") as tmp:
            script=pathlib.Path(tmp)/"scope.sh"
            script.write_text("set -euo pipefail\nexec </dev/null\nprintf 'after_exec\\n'\n/bin/cat >/dev/null\nprintf 'probe_completed\\n'\n")
            p=subprocess.run(["/bin/bash",str(script)],stdin=subprocess.DEVNULL,text=True,capture_output=True,check=True)
            self.assertEqual(p.stdout,"after_exec\nprobe_completed\n")
    def test_actual_scopes_and_transport_sealed(self):
        workflow=(HERE.parent.parent/".github/workflows/retro-android-picker-3706.yml").read_text()
        self.assertNotIn("/bin/bash -s",workflow)
        for name in ("check-refreshed-kvm.sh","prepare-avd-scoped.sh","run-picker-scoped.sh"):
            self.assertIn("exec </dev/null", (HERE/name).read_text())
            self.assertIn('/bin/bash "$GITHUB_WORKSPACE/harness/ci/retro3706/'+name+'"',workflow)
        self.assertIn("Require actual completed picker evidence",workflow)
        self.assertIn("needs: picker",workflow)
        self.assertIn('shell -n getprop',(HERE/"run-picker-scoped.sh").read_text())
        self.assertIn("stdin=sp.DEVNULL",(HERE/"probe.py").read_text())
        self.assertIn('adb("shell","-n"',(HERE/"probe.py").read_text())

if __name__=="__main__":unittest.main(verbosity=2)
