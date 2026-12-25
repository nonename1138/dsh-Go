#!/usr/bin/env python3
"""Resource-only fixture APKs built by stock installed AAPT2, not Android runs."""
import argparse
import pathlib
import subprocess
import tempfile
import unittest
from android_launcher import (PACKAGE, ACTIVITY, TARGET, MAIN, LAUNCHER,
                              manifest_identity, installed_identity,
                              launch_identity, foreground_identity)

FILTER = f'<intent-filter><action android:name="{MAIN}"/><category android:name="{LAUNCHER}"/></intent-filter>'
TARGET_ACTIVITY = '<activity android:name=".MainActivity" android:exported="true"/>'
def alias(name=".LauncherMist", target=".MainActivity", enabled=True, exported=True, filters=FILTER):
    return (f'<activity-alias android:name="{name}" android:targetActivity="{target}" '
            f'android:enabled="{str(enabled).lower()}" android:exported="{str(exported).lower()}">'
            f'{filters}</activity-alias>')

def built(contents, package=PACKAGE, application="", resources=""):
    manifest = (f'<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{package}">'
                '<uses-sdk android:minSdkVersion="23" android:targetSdkVersion="28"/>'
                f'<application android:label="synthetic fixture" {application}>{contents}</application></manifest>')
    with tempfile.TemporaryDirectory(prefix="retro3706-launcher-") as tmp:
        path = pathlib.Path(tmp)
        (path/"AndroidManifest.xml").write_text(manifest, encoding="utf8")
        apk = path/"test.apk"
        compiled=[]
        if resources:
            values=path/"res/values"
            values.mkdir(parents=True)
            (values/"synthetic.xml").write_text("<resources>"+resources+"</resources>",encoding="utf8")
            archive=path/"compiled.zip"
            subprocess.run([SDK.aapt2,"compile","--dir",str(path/"res"),"-o",str(archive)],
                           check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
            compiled=[str(archive)]
        subprocess.run([SDK.aapt2,"link","--manifest",str(path/"AndroidManifest.xml"),
                        "-I",SDK.jar,"-o",str(apk),*compiled], check=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        tree = subprocess.check_output([SDK.aapt2,"dump","xmltree","--file","AndroidManifest.xml",str(apk)],
                                       text=True, stdin=subprocess.DEVNULL,timeout=30)
        # Resource-valued synthetic controls deliberately need AAPT2 XML,
        # not legacy badging's string-only renderer. For the direct/alias
        # regression and literal controls require the old tool's real success.
        if resources:
            return tree,""
        badging = subprocess.check_output([SDK.aapt,"dump","badging",str(apk)],
                                          text=True, stdin=subprocess.DEVNULL,timeout=30)
        return tree,badging

class RealAapt(unittest.TestCase):
    def test_actual_version_stream_and_all_receipts(self):
        # Official 37.0.0 AAPT2 emits its version on stderr. Always merge
        # streams; the real exact tool must satisfy the workflow version gate.
        version=subprocess.check_output([SDK.aapt2,"version"],text=True,
                                        stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,timeout=10)
        self.assertEqual(version.strip(),"Android Asset Packaging Tool (aapt) 2.20-15087165")
        here=pathlib.Path(__file__).resolve().parent
        workflow=(here.parent.parent/".github/workflows/retro-android-picker-3706.yml").read_text()
        scoped=(here/"run-picker-scoped.sh").read_text()
        for text,receipt in ((workflow,"evidence/aapt2.txt"),(workflow,"../../evidence/build-aapt2.txt"),
                             (scoped,"evidence/scoped-aapt2.txt")):
            self.assertIn(f'"$aapt2" version > {receipt} 2>&1',text)
    def identity(self, content, **opts):
        tree,_=built(content,**opts)
        return manifest_identity(tree)
    def reject(self,content,**opts):
        tree,_=built(content,**opts)
        with self.assertRaises(ValueError):
            manifest_identity(tree)
    def test_direct_control_and_alias_counterexample(self):
        direct=f'<activity android:name=".MainActivity" android:exported="true">{FILTER}</activity>'
        tree,badging=built(direct)
        self.assertIn("launchable-activity:",badging)
        self.assertEqual(manifest_identity(tree,historical=False)["activity"],TARGET)
        with self.assertRaises(ValueError): manifest_identity(tree)
        tree,badging=built(TARGET_ACTIVITY+alias()+alias(".LauncherMistAlt",enabled=False))
        # Official old AAPT badging silently lacks the launcher line.
        self.assertIn("package: name='"+PACKAGE+"'",badging)
        self.assertNotIn("launchable-activity:",badging)
        self.assertEqual(manifest_identity(tree),dict(package=PACKAGE,activity=ACTIVITY,target=TARGET,
            kind="activity-alias",component=PACKAGE+"/"+ACTIVITY))
    def test_enabled_alias_and_unrelated_activity(self):
        other='<activity android:name=".Preview" android:exported="true" android:enabled="@bool/unrelated"><intent-filter><action android:name="org.example.custom-action"/><category android:name="android.intent.category.DEFAULT"/></intent-filter><intent-filter><action android:name="@string/custom_action"/><category android:name="android.intent.category.DEFAULT"/></intent-filter></activity>'
        alts="".join(alias(".Launcher"+suffix,enabled=False) for suffix in ("MistAlt","Night","Frost","Ink"))
        resources='<bool name="unrelated">false</bool><string name="custom_action">org.example.action</string>'
        self.assertEqual(self.identity(TARGET_ACTIVITY+alias()+alts+other,resources=resources)["target"],TARGET)
        uncertain=f'<activity android:name=".Uncertain" android:exported="true"><intent-filter><action android:name="@string/custom_action"/><category android:name="{LAUNCHER}"/></intent-filter></activity>'
        self.reject(TARGET_ACTIVITY+alias()+uncertain,resources=resources)
    def test_fully_qualified_alias_target(self):
        self.assertEqual(self.identity(TARGET_ACTIVITY+alias(ACTIVITY,TARGET))["activity"],ACTIVITY)
    def test_disabled_alias(self):
        self.reject(TARGET_ACTIVITY+alias(enabled=False))
    def test_two_enabled_aliases(self):
        self.reject(TARGET_ACTIVITY+alias()+alias(".LauncherNight"))
    def test_direct_and_alias_ambiguous(self):
        self.reject(f'<activity android:name=".MainActivity" android:exported="true">{FILTER}</activity>'+alias())
    def test_disabled_application(self):
        self.reject(TARGET_ACTIVITY+alias(), application='android:enabled="false"')
    def test_disabled_target(self):
        self.reject(TARGET_ACTIVITY.replace('android:exported="true"', 'android:exported="true" android:enabled="false"')+alias())
    def test_unexported_alias(self):
        self.reject(TARGET_ACTIVITY+alias(exported=False))
    def test_wrong_target(self):
        other='<activity android:name=".Other" android:exported="true"/>'
        self.reject(TARGET_ACTIVITY+other+alias(target=".Other"))
    def test_wrong_package(self):
        self.reject(TARGET_ACTIVITY+alias(),package="org.example.notdsh")
    def test_main_and_launcher_in_separate_filters(self):
        self.reject(TARGET_ACTIVITY+alias(filters=f'<intent-filter><action android:name="{MAIN}"/></intent-filter><intent-filter><category android:name="{LAUNCHER}"/></intent-filter>'))
    def test_data_constraint(self):
        self.reject(TARGET_ACTIVITY+alias(filters=FILTER.replace('</intent-filter>','<data android:scheme="example"/></intent-filter>')))

class NativeReceiptParsing(unittest.TestCase):
    def setUp(self):
        self.apk=dict(package=PACKAGE,activity=ACTIVITY,target=TARGET,kind="activity-alias",component=PACKAGE+"/"+ACTIVITY)
        self.short=PACKAGE+"/.LauncherMist"
        self.target=PACKAGE+"/.MainActivity"
        self.uid="package:"+PACKAGE+" uid:10123\n"
        self.resolve="priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=false\n"+self.short+"\n"
        self.start=f"Starting: Intent {{ act={MAIN} cat=[{LAUNCHER}] cmp={self.short} }}\nStatus: ok\nLaunchState: COLD\nActivity: {self.target}\nTotalTime: 100\nWaitTime: 110\nComplete\n"
    def test_installed_short_and_fully_qualified(self):
        for value in (self.resolve,self.resolve.replace(self.short,self.apk["component"])):
            self.assertEqual(installed_identity(self.apk,value,self.uid)["uid"],"10123")
    def test_wrong_missing_duplicate_uninstalled(self):
        for value in ("No activity found\n",self.resolve.replace(self.short,self.target),
                      self.resolve+self.short+"\n",self.resolve.replace(PACKAGE,"org.example.other")):
            with self.assertRaises(ValueError): installed_identity(self.apk,value,self.uid)
        for value in ("", self.uid+self.uid,self.uid.replace("10123","1000"),self.uid.replace(PACKAGE,PACKAGE+".test")):
            with self.assertRaises(ValueError): installed_identity(self.apk,self.resolve,value)
    def test_start_alias_and_target(self):
        self.assertEqual(launch_identity(self.apk,self.start),PACKAGE+"/"+TARGET)
        self.assertEqual(launch_identity(self.apk,self.start.replace("Activity: "+self.target,"Activity: "+self.short)),self.apk["component"])
        self.assertEqual(foreground_identity(self.apk,self.short),self.apk["component"])
        self.assertEqual(foreground_identity(self.apk,self.target),PACKAGE+"/"+TARGET)
    def test_reject_failed_wrong_or_stale_start(self):
        for value in (self.start.replace("Status: ok","Status: timeout"),self.start.replace("Complete",""),
                      self.start.replace("cmp="+self.short,"cmp="+self.target),
                      self.start.replace("cat=["+LAUNCHER+"]",""),self.start.replace("Activity: "+self.target,""),
                      self.start.replace("Activity: "+self.target,"Activity: com.android.settings/.Settings"),
                      self.start+"Warning: Activity not started, intent delivered\n"):
            with self.assertRaises(ValueError): launch_identity(self.apk,value)
        with self.assertRaises(ValueError): foreground_identity(self.apk,"com.android.settings/.Settings")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--aapt",required=True)
    p.add_argument("--aapt2",required=True)
    p.add_argument("--jar",required=True)
    SDK=p.parse_args()
    unittest.main(argv=[__file__],verbosity=2)
