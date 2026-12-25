#!/usr/bin/env python3
"""Drive two test-only APKs sequentially on the same booted disposable emulator."""
import argparse
import hashlib
import json
import pathlib
import re
import struct
import subprocess as sp
import sys
import time
import zipfile

SOURCES={"base":"9a2c6fe1f1323c2e1cf013cd44e453a0ef8190f2","fixed":"b6d1f1f4619365aa516d79fd5da1c72187f95c43"}
SERIAL="emulator-5554"
EXPECTED_ASSET_SHA="ff28e78c5b790b3eafc15ceface32c3f5626ef80f622a726c60b0b802825699a"
# Exact shared test-only compiled launcher parser, same as picker v6.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "retro3706"))
from android_launcher import PACKAGE, ACTIVITY as LAUNCHER, TARGET, MAIN, LAUNCHER as LAUNCHER_CATEGORY
from android_launcher import manifest_identity, installed_identity, launch_identity

class Blocked(RuntimeError):
    pass

def require(ok, reason):
    if not ok: raise Blocked(reason)

def unique(pairs):
    obj={}
    for k,v in pairs:
        require(k not in obj,"duplicate result key")
        obj[k]=v
    return obj

def run(*args, timeout=25):
    return sp.run(args,check=True,text=True,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=timeout).stdout

def sha_bytes(b): return hashlib.sha256(b).hexdigest()
def sha_file(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def apk_native(apk):
    with zipfile.ZipFile(apk) as z:
        manifest=z.read("AndroidManifest.xml")
        require(len(manifest)>8 and struct.unpack("<H",manifest[:2])==(3,),"compiled Android manifest missing")
        names=[n for n in z.namelist() if n.startswith("lib/x86_64/") and pathlib.PurePosixPath(n).name.startswith("libsqlite3") and n.endswith(".so")]
        require(len(names)==1,"missing/ambiguous bundled Android x86_64 SQLite ELF")
        name=names[0]
        binary=z.read(name)
        def elf_x64(data):
            return len(data)>10000 and data[:6]==b"\x7fELF\x02\x01" and struct.unpack("<HH",data[16:20])==(3,62)
        require(elf_x64(binary),"SQLite APK library is not actual x86_64 ELF")
        require("lib/x86_64/libflutter.so" in z.namelist() and elf_x64(z.read("lib/x86_64/libflutter.so")),"actual Android x86_64 Flutter engine absent")
        return {"sqlite_apk_entry":name,"sqlite_apk_library_sha256":sha_bytes(binary),
                "sqlite_apk_library_bytes":len(binary),"sqlite_locked_download_sha256":EXPECTED_ASSET_SHA,
                "sqlite_elf_x86_64_verified":True}

def parse_fields(path):
    out={}
    for line in path.read_text().splitlines():
        k,sep,v=line.partition("=")
        require(sep and k and v and k not in out,"malformed/duplicate receipt fields")
        out[k]=v
    return out

def dump(path,data):
    path.write_text(json.dumps(data,indent=2)+"\n",encoding="utf8")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--adb",required=True,type=pathlib.Path)
    p.add_argument("--aapt2",required=True,type=pathlib.Path)
    p.add_argument("--base-apk",required=True,type=pathlib.Path)
    p.add_argument("--fixed-apk",required=True,type=pathlib.Path)
    p.add_argument("--evidence",required=True,type=pathlib.Path)
    a=p.parse_args()
    out=a.evidence.resolve()
    def adb(*cmd,timeout=25):return run(str(a.adb),"-s",SERIAL,*cmd,timeout=timeout)
    def shell(*cmd,timeout=25):return adb("shell","-n",*cmd,timeout=timeout)
    def exact_platform():
        return {"serial":SERIAL,"boot_completed":shell("getprop","sys.boot_completed").strip(),
                "api":shell("getprop","ro.build.version.sdk").strip(),
                "abi":shell("getprop","ro.product.cpu.abi").strip(),
                "fingerprint":shell("getprop","ro.build.fingerprint").strip()}
    boot=parse_fields(out/"boot-platform.txt")
    require(boot==exact_platform() and boot["boot_completed"]=="1" and boot["api"]=="33" and boot["abi"]=="x86_64","booted stock platform differs")
    def installed(pkg):
        return any(line.strip()=="package:"+pkg for line in shell("pm","list","packages","--user","0",pkg).splitlines())
    apks={"base":a.base_apk,"fixed":a.fixed_apk}
    assets={kind:apk_native(apk) for kind,apk in apks.items()}
    require(assets["base"]==assets["fixed"],"SQLite APK native library differs; comparison not controlled")
    # Actual AAPT2 compiled binary XML, not deprecated badging. Both exact
    # historical APKs must declare the same sole enabled normal launcher alias.
    pkg=PACKAGE
    compiled={}
    for kind,apk in apks.items():
        target=out/kind
        target.mkdir(exist_ok=False)
        tree=run(str(a.aapt2),"dump","xmltree","--file","AndroidManifest.xml",str(apk),timeout=60)
        (target/"apk-manifest.xmltree").write_text(tree,encoding="utf8")
        identity=manifest_identity(tree)
        require(identity==dict(package=pkg,activity=LAUNCHER,target=TARGET,
                               kind="activity-alias",component=pkg+"/"+LAUNCHER),
                "wrong compiled historical APK identity")
        compiled[kind]=identity
        (target/"apk-package.txt").write_text("".join(f"{k}={v}\n" for k,v in identity.items()),encoding="utf8")
    require(compiled["base"]==compiled["fixed"],"packaged default launcher mismatch")
    require(not installed(pkg),"pre-existing app profile preserved; not a fresh test VM")
    order=[]
    for kind,apk in apks.items():
        target=out/kind
        require(exact_platform()==boot and not installed(pkg),"unexpected platform/profile before synthetic install")
        receipt=dict(assets[kind],variant=kind,source=SOURCES[kind],package=pkg,
                     serial=SERIAL,platform=boot,apk_sha256=sha_file(apk),
                     apk_manifest_sha256=sha_file(target/"apk-manifest.xmltree"),
                     compiled_launcher=compiled[kind])
        installed_here=False
        try:
            install=adb("install",str(apk),timeout=120)
            (target/"install.txt").write_text(install,encoding="utf8")
            require(install.splitlines().count("Success")==1 and "Failure" not in install and installed(pkg),"actual synthetic APK install failed")
            installed_here=True
            receipt["install_success"]=True
            uids=shell("pm","list","packages","-U","--user","0",pkg)
            resolved=shell("cmd","package","resolve-activity","--brief","--user","0",
                           "-a",MAIN,"-c",LAUNCHER_CATEGORY,"-p",pkg)
            (target/"pm-uids.txt").write_text(uids,encoding="utf8")
            (target/"pm-resolve.txt").write_text(resolved,encoding="utf8")
            identity=installed_identity(compiled[kind],resolved,uids)
            receipt["app_uid"]=int(identity["uid"])
            receipt["activity"]=identity["activity"]
            receipt["installed_launcher_resolved"]=True
            adb("logcat","-c")
            launch=shell("am","start","-W","--user","0","-a",MAIN,"-c",LAUNCHER_CATEGORY,
                         "-n",identity["component"],timeout=60)
            (target/"am-start.txt").write_text(launch,encoding="utf8")
            receipt["launch_component"]=launch_identity(compiled[kind],launch)
            receipt["launch_success"]=True
            pid_text=shell("pidof",pkg).strip()
            require(re.fullmatch(r"[1-9]\d*",pid_text),"test app PID missing/ambiguous")
            receipt["app_pid"]=int(pid_text)
            deadline=time.monotonic()+360
            report=None
            while time.monotonic()<deadline:
                require(shell("pidof",pkg).strip()==pid_text,"synthetic app unexpectedly exited/restarted")
                log=adb("logcat","-d",f"--pid={pid_text}","-v","brief","flutter:I","*:S")
                markers=[line.split("RETRO4223|",1)[1].strip() for line in log.splitlines() if "RETRO4223|" in line]
                if any(line.startswith("failed|") for line in markers):
                    raise Blocked("actual native benchmark reported inconclusive")
                results=[(i,line.removeprefix("result|")) for i,line in enumerate(markers) if line.startswith("result|")]
                if results:
                    require(len(results)==1 and len(markers)==2 and markers[0]=="start|android-native-v1" and results[0][0]==1,
                            "missing/ambiguous actual process start/result markers")
                    (target/"native-markers.txt").write_text("".join("RETRO4223|"+m+"\n" for m in markers),encoding="utf8")
                    report=json.loads(results[0][1],object_pairs_hook=unique)
                    receipt["start_marker"]="RETRO4223|start|android-native-v1"
                    receipt["result_marker_observed"]=True
                    break
                time.sleep(1)
            require(report is not None,"actual Android benchmark result timed out")
            dump(target/"result.json",report)
        finally:
            if installed_here:
                uninstalled=adb("uninstall",pkg,timeout=60)
                (target/"uninstall.txt").write_text(uninstalled,encoding="utf8")
                require(uninstalled.splitlines().count("Success")==1 and not installed(pkg),"synthetic APK cleanup not verified")
                receipt["synthetic_apk_uninstalled"]=True
        receipt["result_sha256"]=sha_file(target/"result.json")
        dump(target/"native.json",receipt)
        order.append(kind)
        (out/"benchmark-order.txt").write_text("\n".join(order)+"\n")
    require(exact_platform()==boot,"platform changed across paired executions")
    (out/"benchmark-completed.txt").write_text("same_emulator_pair_completed\n")
    return 0

if __name__=="__main__":
    try:raise SystemExit(main())
    except (Blocked,OSError,ValueError,sp.SubprocessError) as e:
        raise SystemExit("INCONCLUSIVE: "+str(e)) from e
