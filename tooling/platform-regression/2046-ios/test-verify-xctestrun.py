"""Synthetic selector/manifest controls, NOT an actual Xcode manifest/build."""
import importlib.util
from pathlib import Path
import plistlib
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("selector",Path(__file__).with_name("verify-xctestrun.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
TARGET="Gesture2046UITests"; APP="io.github.ccch1mneyyy.dshgo"; ARCH="x86_64"


class Manifest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.p=Path(self.tmp.name)/"Products"; self.p.mkdir()
        self.debug=self.p/"Debug-iphonesimulator"
        self.host=self.debug/(TARGET+"-Runner.app")
        self.bundle=self.host/"PlugIns"/(TARGET+".xctest")
        self.app=self.debug/"Runner.app"
        self.make(self.host,"RunnerHost",APP+"."+TARGET+".xctrunner")
        self.make(self.app,"Runner",APP)
        self.make(self.bundle,TARGET,APP+"."+TARGET)
        self.manifest=self.p/"Test_iphonesimulator.xctestrun"
        self.row={"IsUITestBundle":True,"TestHostPath":"__TESTROOT__/Debug-iphonesimulator/"+TARGET+"-Runner.app",
                  "TestBundlePath":"__TESTHOST__/PlugIns/"+TARGET+".xctest","UITargetAppPath":"__TESTROOT__/Debug-iphonesimulator/Runner.app"}
        self.data={"__xctestrun_metadata__":{"FormatVersion":1},TARGET:self.row}
    def tearDown(self):self.tmp.cleanup()
    def make(self,d,name,identifier):
        d.mkdir(parents=True,exist_ok=True)
        (d/"Info.plist").write_bytes(plistlib.dumps({"CFBundleExecutable":name,"CFBundleIdentifier":identifier}))
        (d/name).write_bytes(b"synthetic binary - architecture callback only")
    def run_case(self,archs=lambda _: [ARCH]):
        self.manifest.write_bytes(plistlib.dumps(self.data))
        return m.inspect(self.p,TARGET,APP,ARCH,archs)
    def reject(self):
        with self.assertRaises((ValueError,KeyError,FileNotFoundError)):
            self.run_case()
    def test_format1(self):
        file,r=self.run_case();self.assertEqual(file,self.manifest);self.assertEqual(r["appArch"],ARCH)
    def test_format2(self):
        self.data={"__xctestrun_metadata__":{"FormatVersion":2},"TestConfigurations":[
            {"IsEnabled":False,"TestTargets":[]},{"IsEnabled":True,"TestTargets":[{"BlueprintName":TARGET,**self.row}]}]}
        self.assertEqual(self.run_case()[1]["manifestFormat"],2)
    def test_duplicate_manifest(self):
        (self.p/"another.xctestrun").write_bytes(b"x");self.reject()
    def test_other_target(self):
        self.data["OtherTests"]=self.data.pop(TARGET);self.reject()
    def test_duplicate_target(self):
        self.data["OtherTests"]=self.row;self.reject()
    def test_wrong_app_identity(self):
        self.make(self.app,"Runner","different.app");self.reject()
    def test_wrong_test_identity(self):
        self.make(self.bundle,TARGET,"different.xctest");self.reject()
    def test_wrong_architecture(self):
        with self.assertRaises(ValueError):self.run_case(lambda _:["arm64"])
    def test_wrong_product_path(self):
        self.row["UITargetAppPath"]="/tmp/Runner.app";self.reject()
    def test_missing_test_binary(self):
        (self.bundle/TARGET).unlink();self.reject()
    def test_unknown_placeholder(self):
        self.row["UITargetAppPath"]="__SOME_ROOT__/Runner.app";self.reject()
    def test_destination_artifacts(self):
        self.row["UseDestinationArtifacts"]=True;self.reject()
    def test_unit_bundle(self):
        self.row["IsUITestBundle"]=False;self.reject()
    def test_multiple_enabled_configs(self):
        self.data={"__xctestrun_metadata__":{"FormatVersion":2},"TestConfigurations":[
            {"TestTargets":[{"BlueprintName":TARGET,**self.row}]},{"TestTargets":[{"BlueprintName":TARGET,**self.row}]}]}
        self.reject()


if __name__=="__main__":unittest.main(verbosity=2)
