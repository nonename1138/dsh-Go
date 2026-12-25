#!/usr/bin/env python3
"""Require complete real Android same-emulator results; no timing speedup threshold."""
import argparse
import hashlib
import json
import pathlib
import re
import statistics
import sys

SOURCES={
    "base":("9a2c6fe1f1323c2e1cf013cd44e453a0ef8190f2","fb26a2c8db9cd1fffea0dbaae6af1f484a1f27a9"),
    "fixed":("b6d1f1f4619365aa516d79fd5da1c72187f95c43","2b532f8b8d9b00ad3ea9042235ce38ad067db89e")
}
ASSET_SHA="ff28e78c5b790b3eafc15ceface32c3f5626ef80f622a726c60b0b802825699a"
LOCK_SHA="8765980411f9b6733534efe9d014fad0750fa649590598772c04692deb34886b"
PHASES=["after_exec","adb_connected","boot_verified","benchmark_started","benchmark_completed"]
HASH=re.compile(r"[0-9a-f]{64}")
EXES={"emulator","qemu/linux-x86_64/qemu-system-x86_64","qemu/linux-x86_64/qemu-system-x86_64-headless"}
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "retro3706"))
from android_launcher import PACKAGE, ACTIVITY as LAUNCHER, TARGET, MAIN, LAUNCHER as LAUNCHER_CATEGORY
from android_launcher import manifest_identity, installed_identity, launch_identity


class Inconclusive(ValueError):pass

def require(ok,reason):
    if not ok:raise Inconclusive(reason)

def unique(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,"duplicate JSON key")
        result[k]=v
    return result

def read(root,name):
    s=(root/name).read_text().strip()
    require(s,"empty evidence: "+name)
    return s

def jsonfile(root,name):
    return json.loads(read(root,name),object_pairs_hook=unique)

def fields(text):
    result={}
    for line in text.splitlines():
        k,sep,v=line.partition("=")
        require(sep and k and v and k not in result,"malformed/duplicate receipt field")
        result[k]=v
    return result

def group_set(value):
    require(re.fullmatch(r"\d+(?:,\d+)*",value),"bad group list")
    group=list(map(int,value.split(",")))
    require(group==sorted(set(group)),"bad group list ordering")
    return set(group)

def check_host(root):
    p=fields(read(root,"kvm-provisioning.txt"))
    uid,gid=p["runner_uid"],p["runner_gid"]
    require(uid.isdigit() and gid.isdigit() and int(uid)>0 and int(gid)>0,"not ordinary runner")
    dev=p["device_identity_mode_unchanged"].split(":")
    require(len(dev)==7 and dev[4]=="0" and dev[5].isdigit() and dev[6]=="660","unexpected KVM device")
    original,expected=group_set(p["original_groups"]),group_set(p["expected_groups"])
    if p["provisioning"]=="added_only_kvm":
        require(int(dev[5]) not in original and expected==original|{int(dev[5])},"KVM group delta differs")
    else:
        require(p["provisioning"]=="already_accessible" and expected==original,"unexpected provisioning")
    context={"uid":uid,"gid":gid,"groups":p["expected_groups"],"device":p["device_identity_mode_unchanged"]}
    require(fields(read(root,"prebuild-context.txt"))==context and read(root,"prebuild-completed.txt")=="prebuild_verified","missing prebuild context")
    rows=read(root,"emulator-context.txt").splitlines()
    require(len(rows)==14 and fields("\n".join(rows[:4]))==context,"actual process context incomplete")
    for index, marker in [(4,"after_exec"),(9,"after_boot")]:
        phase=fields("\n".join(rows[index:index+5]))
        require(phase["check"]==marker and phase["launched_executable"] in EXES and phase["launched_process_verified_uid"]==uid
                and phase["launched_process_verified_gid"]==gid and phase["launched_process_groups"]==context["groups"],"actual nonroot process check incomplete")
    require(read(root,"boot-progress.txt").splitlines()==PHASES,"missing actual completion phases")
    require(read(root,"benchmark-completed.txt")=="same_emulator_pair_completed" and read(root,"benchmark-order.txt").splitlines()==["base","fixed"],"same-emulator pair incomplete")
    for name in ["prebuild-accel.txt","accel.txt"]:
        require(re.search(r"(?m)^KVM \(version \d+\) is installed and usable\.?\s*$",read(root,name)) is not None,"missing real KVM check")
    image=fields(read(root,"system-image.txt"))
    require(image=={"Pkg.Revision":"2","AndroidVersion.ApiLevel":"33","SystemImage.Abi":"x86_64"},"unexpected image")
    boot=fields(read(root,"boot-platform.txt"))
    require(boot["boot_completed"]=="1" and boot["serial"]=="emulator-5554" and boot["api"]=="33" and boot["abi"]=="x86_64" and boot["fingerprint"],"actual Android boot not established")
    mem=re.fullmatch(r"MemTotal:\s+(\d+)\s+kB",read(root,"guest-memtotal.txt"))
    require(mem and int(mem.group(1))>=3*1024*1024,"expected 4 GiB-configured guest unavailable")
    return boot

def int_eq(report,key,v):
    require(type(report[key]) is int and report[key]==v,"wrong "+key)

def sha_eq(a,b):
    return isinstance(a,str) and HASH.fullmatch(a) and a==b

def verify_payload(report,native):
    for key,value in {"contract":"android-native-v1","verdict":"verified","platform":"android","abi":"android_x64","sqlite_version":"3.54.1"}.items():
        require(report[key]==value,"wrong actual "+key)
    require(report["sqlite_loaded_own_package"] is True and report["sqlite_loaded_location"] in ("apk_direct","apk_extracted") and report["sqlite_loaded_name"]==pathlib.PurePosixPath(native["sqlite_apk_entry"]).name,"SQLite symbol not proven from actual installed package APK")
    require(native["sqlite_elf_x86_64_verified"] is True and native["sqlite_locked_download_sha256"]==ASSET_SHA
            and HASH.fullmatch(native["sqlite_apk_library_sha256"]) and type(native["sqlite_apk_library_bytes"]) is int and native["sqlite_apk_library_bytes"]>10000,"wrong native SQLite ELF")
    require(isinstance(report["sqlite_source_id"],str) and len(report["sqlite_source_id"])>20
            and HASH.fullmatch(report["sqlite_compile_options_sha256"]),"missing actual SQLite source/options")
    for key,value in {"turns":12,"description_utf8":462000,"nodes":25,"distinct_inspections":12,
                      "distinct_request_bodies":12,"historic_round_trips":12,"warmups":2,"tree_nodes":25,
                      "exact_fields_compared":12,"tree_checks":9,"model_calls":12,"network_attempts":0}.items():
        int_eq(report,key,value)
    for key in ["sqlite_json1_verified","all_tree_sample_hashes_match","physical_rows_unchanged","usage_unchanged","model_events_only","debug_emulator_timing_only","synthetic_fixture_deleted"]:
        require(report[key] is True,"missing positive "+key)
    for key in ["tree_expected_sha256","logical_tree_sha256"]:
        require(HASH.fullmatch(report[key]),"missing hash "+key)
    require(sha_eq(report["physical_before_sha256"],report["physical_after_sha256"]),"physical rows changed")
    require(sha_eq(report["usage_before_sha256"],report["usage_after_sha256"]),"usage changed")
    sizes=report["inspection_node_extra_bytes"]
    require(isinstance(sizes,list) and len(sizes)==12 and all(type(x) is int and x>0 for x in sizes)
            and report["inspection_node_extra_total"]==sum(sizes),"incomplete snapshot fixture bytes")
    for before,after in [("db_bytes_before","db_bytes_after"),("db_pages_before","db_pages_after")]:
        require(type(report[before]) is int and report[before]>0 and report[before]==report[after],"branch read changed database size/pages")
    require(type(report["db_page_size"]) is int and report["db_page_size"]>0,"missing SQLite page size")
    samples=report["tree_samples_us"]
    require(isinstance(samples,list) and len(samples)==7 and all(type(x) is int and x>0 for x in samples),"not seven real positive timing samples")
    require(type(report["tree_median_us"]) is int and report["tree_median_us"]==statistics.median(samples),"timing median mismatch")
    return report

def file_hashes(text):
    result={}
    for line in text.splitlines():
        h,name=line.split(maxsplit=1)
        require(HASH.fullmatch(h) and name not in result,"invalid fixture digest")
        result[name]=h
    return result

def assess(root,harness):
    require(re.fullmatch(r"[0-9a-f]{40}",harness) and read(root,"harness.txt")==harness,"wrong test-only fixture commit")
    boot=check_host(root)
    known=file_hashes(read(root,"harness-sha256.txt"))
    expected_files={"main.dart","benchmark.dart","t24_engine_harness.dart"}
    fixtures=[]
    receipts=[]
    reports=[]
    for kind,(source,tree) in SOURCES.items():
        build=root/("build-"+kind)
        require(read(build,"source.txt")==source and read(build,"source-tree.txt")==tree,"wrong historical source")
        require(fields(read(build,"sqlite3-lock.txt"))=={"version":"3.9.1","package_sha256":LOCK_SHA},"wrong package lock")
        require(fields(read(build,"source-launcher.txt"))=={"package":PACKAGE,"launcher":LAUNCHER,"target":PACKAGE+".MainActivity"},"historical source default launcher differs")
        hashes=file_hashes(read(build,"fixture-sha256.txt"))
        require(set(hashes)==expected_files and all(known["harness/ci/retro4223/"+k]==v for k,v in hashes.items()),"wrong identical source fixture")
        fixtures.append((hashes,read(build,"pubspec-lock-sha256.txt")))
        directory=root/kind
        native=jsonfile(directory,"native.json")
        report=jsonfile(directory,"result.json")
        require(native["variant"]==kind and native["source"]==source and native["platform"]==boot and native["serial"]=="emulator-5554","wrong native subject/platform")
        compiled_xml=directory/"apk-manifest.xmltree"
        compiled=manifest_identity(read(directory,"apk-manifest.xmltree"))
        require(compiled==dict(package=PACKAGE,activity=LAUNCHER,target=TARGET,kind="activity-alias",component=PACKAGE+"/"+LAUNCHER)
                and compiled==fields(read(directory,"apk-package.txt"))==native["compiled_launcher"]
                and sha_eq(native["apk_manifest_sha256"],hashlib.sha256(compiled_xml.read_bytes()).hexdigest()),
                "compiled APK default launcher provenance mismatch")
        installed=installed_identity(compiled,read(directory,"pm-resolve.txt"),read(directory,"pm-uids.txt"))
        require(native["package"]==PACKAGE and native["activity"]==LAUNCHER==installed["activity"]
                and native["app_uid"]==int(installed["uid"]) and native["installed_launcher_resolved"] is True,
                "actual Android PackageManager default launcher not verified")
        require(native["launch_component"]==launch_identity(compiled,read(directory,"am-start.txt")),
                "actual native MAIN/LAUNCHER alias launch mismatch")
        for receipt in ("install.txt","uninstall.txt"):
            outcome=read(directory,receipt)
            require(outcome.splitlines().count("Success")==1 and "Failure" not in outcome,"missing actual APK lifecycle "+receipt)
        markers=read(directory,"native-markers.txt").splitlines()
        require(len(markers)==2 and markers[0]=="RETRO4223|start|android-native-v1" and markers[1].startswith("RETRO4223|result|")
                and json.loads(markers[1].removeprefix("RETRO4223|result|"),object_pairs_hook=unique)==report,
                "native marker evidence differs from actual result")
        require(type(native["app_uid"]) is int and native["app_uid"]>=10000 and type(native["app_pid"]) is int and native["app_pid"]>0,"missing actual UID/PID")
        for key in ["install_success","launch_success","result_marker_observed","synthetic_apk_uninstalled"]:
            require(native[key] is True,"incomplete actual "+key)
        require(native["start_marker"]=="RETRO4223|start|android-native-v1","missing actual start marker")
        require(sha_eq(native["apk_sha256"],read(build,"apk-sha256.txt")) and sha_eq(native["result_sha256"],hashlib.sha256((directory/"result.json").read_bytes()).hexdigest()),"APK/result hash mismatch")
        reports.append(verify_payload(report,native))
        receipts.append(native)
    require(fixtures[0]==fixtures[1],"different fixture or dependency lock")
    require(read(root,"aapt2.txt")==read(root,"scoped-aapt2.txt")=="Android Asset Packaging Tool (aapt) 2.20-15087165","exact AAPT2 tool identity differed before installed APK check")
    a,b=reports
    for key in ["sqlite_version","sqlite_source_id","sqlite_compile_options_sha256","sqlite_loaded_name","sqlite_loaded_location","sqlite_loaded_own_package",
                "logical_tree_sha256","usage_before_sha256","inspection_node_extra_bytes","inspection_node_extra_total","db_page_size"]:
        require(a[key]==b[key],"not comparable across actual runs: "+key)
    for key in ["package","activity","sqlite_apk_entry","sqlite_apk_library_sha256","sqlite_apk_library_bytes","platform","serial"]:
        require(receipts[0][key]==receipts[1][key],"paired native identity differs: "+key)
    return {
        "status":"same_emulator_android_tree_correctness_verified",
        "platform":boot,
        "scope":"Actual same stock Android API33 x86_64 emulator, Flutter debug, synthetic fixture only; measured distribution not release/mobile guarantee.",
        "base":a,"fixed":b,
        "median_ratio_base_over_fixed":a["tree_median_us"]/b["tree_median_us"],
        "limit":"Independent random IDs normalized only across legs; raw rows/usage unchanged per leg. No snapshot retention or disk-size reduction claim. Execution order baseline then candidate; host/JIT/cache variance remains."
    }

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--evidence",type=pathlib.Path,required=True)
    p.add_argument("--harness",required=True)
    p.add_argument("--receipt",type=pathlib.Path,required=True)
    args=p.parse_args()
    try:
        result=assess(args.evidence,args.harness)
        args.receipt.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result,indent=2))
    except (OSError,ValueError,TypeError,KeyError,IndexError) as e:
        raise SystemExit("INCONCLUSIVE: "+str(e)) from e
if __name__=="__main__":main()
