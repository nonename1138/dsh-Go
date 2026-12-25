#!/usr/bin/env python3
"""Independent mandatory positive evidence gate; no emulator or tool execution."""
import argparse
import hashlib
import json
import pathlib
import re

from android_launcher import (manifest_identity, installed_identity, launch_identity, foreground_identity)

GET = "android.intent.action.GET_CONTENT"
PICK = "android.provider.action.PICK_IMAGES"
SOURCES = {
    "base": ("da15c4d81b3c56b58c070838898fcb7a3df33d73", "e3147fbf259c3d398ad486ff0bf521f64e7ab213"),
    "fixed": ("f5919cd7c7bb47929c96c0c248acafcb941ee20d", "87e90ee13e3f704cbcbbd13e6c892406ee18d536"),
}
PHASES = ["after_exec", "adb_connected", "boot_verified", "apk_installed", "launcher_resolved", "probe_started", "probe_completed"]
DART_SHA = "fcc2c7ef48995ca67408aae3f1ee52489e88bcb4e5bfc3fd4da55da4aece2887"
SCOPE = "synthetic AOSP emulator; no OEM or permission changes"
COMPONENT = re.compile(r"[A-Za-z0-9_.$]+/[A-Za-z0-9_.$]+")
HEX = re.compile(r"[0-9a-f]{64}")
EXES = {"emulator", "qemu/linux-x86_64/qemu-system-x86_64", "qemu/linux-x86_64/qemu-system-x86_64-headless"}

class Inconclusive(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise Inconclusive(reason)

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key: " + key)
        result[key] = value
    return result

def jsonfile(path):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique_object)

def text(root, name):
    value=(root/name).read_text(encoding="utf8").strip()
    require(value, "empty evidence: " + name)
    return value

def fields(lines):
    result={}
    for line in lines:
        key,sep,value=line.partition("=")
        require(sep and key and value and key not in result, "malformed/duplicate receipt field")
        result[key]=value
    return result

def group_set(value):
    require(re.fullmatch(r"\d+(?:,\d+)*",value), "invalid group list")
    ordered=[int(x) for x in value.split(",")]
    require(ordered==sorted(set(ordered)), "unexpected duplicate/unsorted group list")
    return set(ordered)

def check_context(root):
    prov=fields(text(root,"kvm-provisioning.txt").splitlines())
    uid,gid=prov["runner_uid"],prov["runner_gid"]
    require(uid.isdigit() and gid.isdigit() and int(uid)>0 and int(gid)>0,"not an unprivileged runner")
    device=prov["device_identity_mode_unchanged"]
    pieces=device.split(":")
    require(len(pieces)==7 and pieces[4]=="0" and pieces[5].isdigit() and pieces[6]=="660","unexpected KVM device owner/group/mode")
    kvm=int(pieces[5])
    original=group_set(prov["original_groups"])
    expected=group_set(prov["expected_groups"])
    if prov["provisioning"]=="added_only_kvm":
        require(kvm not in original and expected==original|{kvm},"group delta not exactly KVM")
    else:
        require(prov["provisioning"]=="already_accessible" and expected==original,"unexpected group provision")
    initial={"uid":uid,"gid":gid,"groups":prov["expected_groups"],"device":device}
    require(fields(text(root,"prebuild-context.txt").splitlines())==initial,"prebuild group context differs")
    require(text(root,"prebuild-completed.txt")=="prebuild_verified","prebuild did not finish")
    require("retro3706" in text(root,"prebuild-avds.txt").splitlines(),"AVD was not created")
    for name in ("prebuild-accel.txt","accel.txt"):
        require(re.search(r"(?m)^KVM \(version \d+\) is installed and usable\.?\s*$",text(root,name)) is not None,"missing real acceleration check")
    rows=text(root,"emulator-context.txt").splitlines()
    require(len(rows)==14 and fields(rows[:4])==initial,"missing or incomplete actual emulator process checks")
    for index,marker in ((4,"after_exec"),(9,"after_boot")):
        item=fields(rows[index:index+5])
        require(item["check"]==marker and item["launched_executable"] in EXES,"incorrect actual emulator executable/phase")
        require(item["launched_process_verified_uid"]==uid and item["launched_process_verified_gid"]==gid
                and item["launched_process_groups"]==initial["groups"],"actual emulator user/group differs")
    require(text(root,"boot-progress.txt").splitlines()==PHASES,"missing/incorrect native phase completion")

def stock_picker(value):
    if not isinstance(value,str) or not COMPONENT.fullmatch(value):
        return False
    pkg=value.split("/",1)[0]
    family=("documentsui" in pkg or "mediaprovider" in pkg or "providers.media" in pkg
            or "photopicker" in pkg or "intentresolver" in pkg
            or (pkg=="android" and ("ResolverActivity" in value or "ChooserActivity" in value)))
    return family and (pkg=="android" or pkg.startswith(("com.android.","com.google.android.")))

def check_route(item,case,expected,uid):
    require(item["case"]==case and item["action"]==expected,"unexpected actual picker action/case")
    require(type(item["native_start_uid"]) is int and item["native_start_uid"]==uid,"picker start UID not the installed test app")
    require(type(item["matching_start_count"]) is int and item["matching_start_count"]>0,"missing actual app-originating ActivityTaskManager START")
    require(item["start_marker"]==f"RETRO_PICKER|{case}|start","missing fresh test start marker")
    require(item["resolved_component"] is None or isinstance(item["resolved_component"],str) and COMPONENT.fullmatch(item["resolved_component"]),"invalid observed resolved component")
    require(stock_picker(item["visible_component"]),"no actual stock picker/resolver foreground")

def check_payload(value,count,colors,case):
    require(type(value["count"]) is int and value["count"]==count,"wrong native selection/cancel count")
    require(isinstance(value["colors"],str) and value["colors"] in colors,"wrong returned synthetic colors")
    require(value["result_marker"]==f"RETRO_PICKER|{case}|result|count={count}|colors={value['colors']}","missing/mismatched actual synthetic callback marker")

def check_launch(root, item, index, apk):
    prefix="app-launch-"+str(index)+"-"+item["case"]
    started=launch_identity(apk,text(root,prefix+".txt"))
    resumed=foreground_identity(apk,text(root,prefix+"-foreground.txt"))
    require(item["launch"]==dict(index=index,requested_component=apk["component"],
                                 started_component=started,resumed_component=resumed),
            "actual normal alias launch/foreground receipt mismatch")

def check_result(root,report,variant,source,api,boot,apk,installed):
    require(variant in SOURCES and SOURCES[variant][0]==source and api==33,"unexpected historical subject/API")
    require(report["probe_contract"]=="native-picker-v6" and report["scope"]==SCOPE,"wrong actual test scope")
    require(report["source"]==source and report["variant"]==variant and type(report["api"]) is int and report["api"]==api,"wrong native result source/variant/API")
    require(report["serial"]=="emulator-5554" and report["abi"]=="x86_64","wrong actual emulator")
    require(report["package"]==apk["package"] and report["activity"]==apk["activity"]
            and report["target"]==apk["target"],"result not from the built/installed launcher APK")
    require(re.fullmatch(r"[A-Za-z0-9_.]+",report["package"]) and re.fullmatch(r"[A-Za-z0-9_.$]+",report["activity"]),"malformed APK package/activity")
    require(type(report["app_uid"]) is int and report["app_uid"]==int(installed["uid"])
            and report["app_uid"]>=10000,"test app UID not verified by installed PackageManager")
    require(boot["serial"]==report["serial"] and boot["boot_completed"]=="1" and boot["api"]==str(api)
            and boot["abi"]==report["abi"] and boot["fingerprint"]==report["fingerprint"]
            and isinstance(report["fingerprint"],str) and report["fingerprint"].strip(),"boot/result platform mismatch")
    require(report["verdict"]=="verified" and report["route_status"]=="verified","native route not positively verified")
    require(stock_picker(report["os_visual_picker_resolution"]),"actual OS visual picker did not resolve")
    expected=GET if variant=="base" else PICK
    require(report["expected_app_action"]==expected,"wrong expected app contract")
    require(type(report["app_visual_contract_met"]) is bool and report["app_visual_contract_met"] is (variant=="fixed"),"wrong baseline/fixed visual contract result")
    require(type(report["baseline_legacy_action_observed"]) is bool and report["baseline_legacy_action_observed"] is (variant=="base"),"wrong baseline legacy control")
    require(isinstance(report["route"],list) and len(report["route"])==3,"incomplete/duplicate native cancel routes")
    for index,(item,case) in enumerate(zip(report["route"],["multi","one","forum"]),1):
        check_route(item,case,expected,report["app_uid"])
        check_launch(root,item,index,apk)
        check_payload(item["cancel_result"],0,{"none"},case)
    if variant=="base":
        require(report["selection_status"]=="not_requested_for_legacy_control" and report["selection"]==[],"unexpected legacy selection assertion")
    else:
        sel=report["selection"]
        require(report["selection_status"]=="verified" and isinstance(sel,list) and len(sel)==2,"missing actual fixed selection evidence")
        check_route(sel[0],"multi",expected,report["app_uid"])
        check_launch(root,sel[0],4,apk)
        check_payload(sel[0]["result"],2,{"red,blue","blue,red"},"multi")
        check_route(sel[1],"one",expected,report["app_uid"])
        check_launch(root,sel[1],5,apk)
        check_payload(sel[1]["result"],1,{"red","blue"},"one")
    return expected

def assess(root,variant,source,api,harness):
    require(source==SOURCES[variant][0] and text(root,"source.txt")==source and text(root,"source-tree.txt")==SOURCES[variant][1],"wrong exact historical source tree")
    require(re.fullmatch(r"[0-9a-f]{40}",harness) and text(root,"harness.txt")==harness,"wrong test-only fixture commit")
    require(text(root,"probe-sha256.txt").split()[0]==DART_SHA,"changed production-adapter Dart fixture")
    require(text(root,"source-launcher-sha256.txt").splitlines()==[
        "a47cc95452bc5dc085c3bf3243fc5242857e808e667c0555d890c96d9ec99677  source/app/android/app/src/main/AndroidManifest.xml",
        "227b09a0a5fc7395b9c5f8143ee75df732e8e0eb95b4052e3af2f0ed2911cfa4  source/app/android/app/build.gradle.kts"],"wrong actual historical Android launcher source")
    require(HEX.fullmatch(text(root,"apk-sha256.txt").split()[0]) and HEX.fullmatch(text(root,"pubspec-lock-sha256.txt").split()[0]),"missing APK or source lock hash")
    image=fields(text(root,"system-image.txt").splitlines())
    require(image=={"Pkg.Revision":"2","AndroidVersion.ApiLevel":"33","SystemImage.Abi":"x86_64"},"unexpected stock Android system image")
    check_context(root)
    install=text(root,"install.txt")
    require("Success" in install.splitlines() and "Failure" not in install,"actual APK installation not verified")
    boot=fields(text(root,"boot-platform.txt").splitlines())
    # Recompute both identity receipts from the actual raw compiled APK and
    # installed PackageManager outputs. A label or claimed activity is not proof.
    aapt2=text(root,"aapt2.txt")
    require(aapt2=="Android Asset Packaging Tool (aapt) 2.20-15087165"
            and aapt2==text(root,"build-aapt2.txt")==text(root,"scoped-aapt2.txt"),"wrong AAPT2 version or stage mismatch")
    xml=text(root,"apk-manifest.xmltree")
    require(xml==text(root,"scoped-apk-manifest.xmltree"),"actual built/scoped APK XML differs")
    apk=manifest_identity(xml)
    require(apk==fields(text(root,"apk-package.txt").splitlines())
            ==fields(text(root,"scoped-apk-package.txt").splitlines()),"claimed packaged launcher identity differs")
    installed=installed_identity(apk,text(root,"pm-resolve.txt"),text(root,"pm-uids.txt"))
    require(installed==fields(text(root,"installed-launcher.txt").splitlines()),"claimed installed launcher identity differs")
    report=jsonfile(root/"result.json")
    expected=check_result(root,report,variant,source,api,boot,apk,installed)
    return {"status":"native_evidence_verified","variant":variant,"source":source,
            "source_tree":SOURCES[variant][1],"harness":harness,"api":api,
            "abi":report["abi"],"fingerprint":report["fingerprint"],"package":report["package"],
            "activity":report["activity"],"target":report["target"],"app_uid":report["app_uid"],"app_action":expected,
            "packaged_manifest_sha256":hashlib.sha256((root/"apk-manifest.xmltree").read_bytes()).hexdigest(),
            "installed_component":installed["component"],
            "route_count":len(report["route"]),"selection_count":len(report["selection"]),
            "app_visual_contract_met":report["app_visual_contract_met"],
            "result_sha256":hashlib.sha256((root/"result.json").read_bytes()).hexdigest()}

def paired(base,fixed,harness):
    reports=[]
    for root,variant in ((base,"base"),(fixed,"fixed")):
        receipt=assess(root,variant,SOURCES[variant][0],33,harness)
        require(jsonfile(root/"verified-native-result.json")==receipt,"missing/mismatched independent per-leg receipt")
        reports.append(receipt)
    a,b=reports
    for key in ("api","abi","fingerprint","package","activity","target","installed_component","harness"):
        require(a[key]==b[key],"paired platform/fixture mismatch: "+key)
    for filename in ("harness-sha256.txt","system-image.txt","runner-image.txt","sdk-tools.txt",
                     "emulator-version.txt","flutter.txt","java.txt","aapt.txt","aapt2.txt","probe-sha256.txt","host-packages-installed.txt"):
        require(text(base,filename)==text(fixed,filename),"paired toolchain/fixture mismatch: "+filename)
    # adb and Gradle receipts include different hosted Linux kernel strings;
    # compare installed actual versions, not unrelated VM kernel identity.
    require(text(base,"adb.txt").splitlines()[:3]==text(fixed,"adb.txt").splitlines()[:3],"paired actual adb version mismatch")
    require(re.search(r"(?m)^Gradle 9\.3\.1\s*$",text(base,"gradle.txt"))
            and re.search(r"(?m)^Gradle 9\.3\.1\s*$",text(fixed,"gradle.txt")),"paired Gradle version mismatch")
    return {"status":"paired_native_contract_verified","scope":SCOPE,"baseline":a,"fixed":b,
            "limit":"Stock Android API33 emulator, not reporter OEM device or API36/37. Baseline UI may be rerouted by Android policy."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evidence",type=pathlib.Path)
    p.add_argument("--variant",choices=["base","fixed"])
    p.add_argument("--source")
    p.add_argument("--api",type=int)
    p.add_argument("--base",type=pathlib.Path)
    p.add_argument("--fixed",type=pathlib.Path)
    p.add_argument("--harness",required=True)
    p.add_argument("--receipt",type=pathlib.Path,required=True)
    args=p.parse_args()
    try:
        if args.base and args.fixed and not args.evidence:
            receipt=paired(args.base,args.fixed,args.harness)
        elif args.evidence and args.variant and args.source and args.api:
            receipt=assess(args.evidence,args.variant,args.source,args.api,args.harness)
        else:
            raise Inconclusive("incomplete native evidence arguments")
        args.receipt.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf8")
        print(json.dumps(receipt,indent=2))
    except (OSError,ValueError,KeyError,TypeError,IndexError) as e:
        raise SystemExit("INCONCLUSIVE: "+str(e)) from e
if __name__=="__main__":
    main()
