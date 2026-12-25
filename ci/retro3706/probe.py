#!/usr/bin/env python3
"""Real emulator UI route + canceled picker callbacks, and synthetic image pick on fixed ref."""
import argparse
import json
import pathlib
import re
import struct
import subprocess as sp
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
import zlib

from android_launcher import MAIN, LAUNCHER, fields, launch_identity, foreground_identity

GET = "android.intent.action.GET_CONTENT"
PICK = "android.provider.action.PICK_IMAGES"
ACTION = re.compile(r"\bact=(" + re.escape(GET) + "|" + re.escape(PICK) + r")\b")
COMPONENT = re.compile(r"\bcmp=([\w.$]+/[\w.$]+)")
BOUNDS = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")

class Blocked(RuntimeError):
    pass

def run(*args, timeout=25):
    return sp.run(args, check=True, text=True, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=timeout).stdout

def poll(fn, secs=30):
    deadline = time.monotonic() + secs
    while time.monotonic() < deadline:
        try:
            outcome = fn()
            if outcome is not None and outcome is not False:
                return outcome
        except (sp.SubprocessError, ET.ParseError):
            pass
        time.sleep(.6)
    raise Blocked("timeout waiting for expected emulator UI or event")

def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)

def png(rgb):
    pixels = b"".join(b"\0" + bytes(rgb) * 128 for _ in range(128))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR",struct.pack(">IIBBBBB",128,128,8,2,0,0,0)) + chunk(b"IDAT",zlib.compress(pixels)) + chunk(b"IEND",b"")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--serial", default="emulator-5554", choices=["emulator-5554"])
    p.add_argument("--package", required=True)
    p.add_argument("--activity", required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--expected-uid", type=int, required=True)
    p.add_argument("--variant", choices=["base","fixed"], required=True)
    p.add_argument("--api", type=int, choices=[33,36,37], required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--report", type=pathlib.Path, required=True)
    a = p.parse_args()
    assert re.fullmatch(r"[a-zA-Z0-9_.]+", a.package)
    assert re.fullmatch(r"[a-zA-Z0-9_.$]+", a.activity)
    assert re.fullmatch(r"[a-zA-Z0-9_.$]+", a.target)
    assert a.expected_uid >= 10000
    assert re.fullmatch(r"[0-9a-f]{40}", a.source)
    def adb(*cmd, timeout=25):
        return run("adb","-s",a.serial,*cmd, timeout=timeout)
    def shell(*cmd, timeout=25):
        return adb("shell","-n",*cmd,timeout=timeout)
    def log():
        return adb("logcat","-d","-v","brief","ActivityTaskManager:I","ActivityManager:I","flutter:I","*:S")
    def tree():
        # Every attempt uses a fresh, test-owned path. Never parse an old failed dump.
        path="/sdcard/retro3706-ui-"+uuid.uuid4().hex+".xml"
        try:
            result=shell("uiautomator","dump",path,timeout=12)
            if path not in result or "ERROR" in result:
                raise ET.ParseError("fresh UI dump failed")
            return ET.fromstring(adb("exec-out","cat",path))
        finally:
            try:
                shell("rm","-f",path,timeout=5)
            except sp.SubprocessError:
                pass
    def rect(node):
        match = BOUNDS.fullmatch(node.get("bounds",""))
        if not match:
            return None
        x1,y1,x2,y2 = map(int,match.groups())
        return (x1,y1,x2,y2) if x1<x2 and y1<y2 else None
    def click(bounds):
        x1,y1,x2,y2 = bounds
        shell("input","tap",str((x1+x2)//2),str((y1+y2)//2))
    def probe_button(label):
        matches = {rect(n) for n in tree().iter("node") if n.get("package")==a.package and
                   label in (n.get("text"),n.get("content-desc")) and rect(n)}
        return next(iter(matches)) if len(matches)==1 else None
    def foreground():
        d = shell("dumpsys","activity","activities")
        for line in d.splitlines():
            if not re.search(r"topResumedActivity|mResumedActivity",line):
                continue
            m = re.search(r"\bu\d+\s+([\w.$]+/[\w.$]+)",line)
            if m:
                return m.group(1)
        return None
    def picker_foreground():
        c = foreground()
        if not c or c.split("/",1)[0]==a.package:
            return None
        pkg = c.split("/",1)[0]
        # A visible picker/resolver component is a separate observation from
        # the app-originating action. Keep this check limited to stock OS picker
        # families; do not label an arbitrary system settings/launcher activity a picker.
        likely = ("documentsui" in pkg or "mediaprovider" in pkg or
                  "providers.media" in pkg or "photopicker" in pkg or
                  "intentresolver" in pkg or
                  (pkg == "android" and ("ResolverActivity" in c or "ChooserActivity" in c)))
        return c if likely and pkg.startswith(("com.android.", "com.google.android.", "android")) else None
    def route(case, uid):
        lines = log().splitlines()
        # Require a START from the exact test app uid, not an unrelated system reroute.
        events=[]
        started=False
        for line in lines:
            if f"RETRO_PICKER|{case}|start" in line:
                started=True
            if not started:
                continue
            m = ACTION.search(line)
            origin = re.search(r"\bfrom uid (\d+)\b",line)
            if "START " not in line or not m or not origin or int(origin.group(1))!=uid:
                continue
            c = COMPONENT.search(line)
            events.append((m.group(1),c.group(1) if c else None,int(origin.group(1))))
        if not events:
            return None
        first = events[0]
        if any(x[0]!=first[0] for x in events):
            raise Blocked("ambiguous app-originating picker intents")
        return {"action":first[0],"resolved_component":first[1],
                "native_start_uid":first[2],"matching_start_count":len(events),
                "start_marker":f"RETRO_PICKER|{case}|start"}
    def read_result(case):
        # Strict known test markers; no raw system log or user content retained.
        matches=[]
        started=False
        for line in log().splitlines():
            if f"RETRO_PICKER|{case}|start" in line:
                started=True
            if not started or f"RETRO_PICKER|{case}|result|" not in line:
                continue
            m=re.search(r"RETRO_PICKER\|"+case+r"\|result\|(count=(\d+)\|colors=(?:none|(?:red|blue|other|invalid)(?:,(?:red|blue|other|invalid))*)|error)\s*$",line)
            if m:
                if m.group(1)=="error":
                    raise Blocked("public picker returned an error")
                payload=m.group(1)
                matches.append({"count":int(m.group(2)), "colors":payload.split("colors=")[1],
                                "result_marker":m.group(0).strip()})
        return matches[-1] if matches else None
    expected = GET if a.variant=="base" and a.api<36 else PICK
    report = dict(source=a.source,variant=a.variant,api=a.api,expected_app_action=expected,
                  serial=a.serial,package=a.package,activity=a.activity,target=a.target,
                  probe_contract="native-picker-v6",route=[],selection=[],
                  scope="synthetic AOSP emulator; no OEM or permission changes")
    a.report.parent.mkdir(parents=True, exist_ok=True)
    try:
        if int(shell("getprop","ro.build.version.sdk").strip())!=a.api: raise Blocked("wrong API")
        if shell("getprop","ro.product.cpu.abi").strip()!="x86_64": raise Blocked("wrong ABI")
        report["fingerprint"]=shell("getprop","ro.build.fingerprint").strip()
        report["abi"]="x86_64"
        support=shell("cmd","package","resolve-activity","--brief","-a",PICK,"-t","image/jpeg")
        components=re.findall(r"(?m)^([\w.$]+/[\w.$]+)\s*$",support)
        if "No activity found" in support or not components:
            raise Blocked("OS visual picker unavailable or not resolved")
        report["os_visual_picker_resolution"]=components[-1]
        apk=fields((a.report.parent/"apk-package.txt").read_text(encoding="utf8"))
        installed=fields((a.report.parent/"installed-launcher.txt").read_text(encoding="utf8"))
        if (apk["package"],apk["activity"],apk["target"])!=(a.package,a.activity,a.target):
            raise Blocked("probe arguments differ from compiled launcher")
        if installed["component"]!=apk["component"] or int(installed["uid"])!=a.expected_uid:
            raise Blocked("installed launcher receipt differs from probe arguments")
        uids=shell("pm","list","packages","-U","--user","0",a.package)
        match=re.search(r"^package:"+re.escape(a.package)+r"\s+uid:(\d+)$",uids,re.M)
        if not match: raise Blocked("test APK UID not verified")
        uid=int(match.group(1))
        if uid != a.expected_uid: raise Blocked("installed app UID changed before probe")
        report["app_uid"]=uid
        launches=0
        def launch_and_open(case,label):
            nonlocal launches
            launches+=1
            prefix=f"app-launch-{launches}-{case}"
            shell("am","force-stop","--user","0",a.package)
            output_path=a.report.parent/(prefix+".txt")
            try:
                output=shell("am","start","-W","--user","0","-a",MAIN,"-c",LAUNCHER,"-n",apk["component"])
            except sp.CalledProcessError as exc:
                output_path.write_text(exc.stdout or "",encoding="utf8")
                raise
            output_path.write_text(output,encoding="utf8")
            started=launch_identity(apk,output)
            node=poll(lambda:probe_button(label),45)
            visible=foreground()
            if visible is None: raise Blocked("no resumed app after verified normal launcher start")
            resumed=foreground_identity(apk,visible)
            (a.report.parent/(prefix+"-foreground.txt")).write_text(visible+"\n",encoding="utf8")
            launch=dict(index=launches,requested_component=apk["component"],
                        started_component=started,resumed_component=resumed)
            # Dedicated fresh test VM only; no existing device/session/user log.
            adb("logcat","-c")
            click(node)
            native=poll(lambda:route(case,uid),25)
            actual=poll(picker_foreground,25)
            if native["action"]!=expected:
                raise Blocked(f"unexpected app-originating action: {native['action']}")
            return {"case":case,**native,"visible_component":actual,"launch":launch}
        def cancel(case,label):
            observed=launch_and_open(case,label)
            shell("input","keyevent","KEYCODE_BACK")
            result=poll(lambda:read_result(case),25)
            if result["count"]!=0: raise Blocked("cancel returned nonzero selections")
            if not poll(lambda:probe_button(label),20): raise Blocked("app UI did not resume")
            observed["cancel_result"]=result
            report["route"].append(observed)
        cancel("multi","RETRO_MULTI")
        cancel("one","RETRO_ONE")
        cancel("forum","RETRO_FORUM")
        report["route_status"]="verified"
        report["app_visual_contract_met"]=all(item["action"]==PICK for item in report["route"])
        report["baseline_legacy_action_observed"]=(a.variant=="base" and a.api<36 and not report["app_visual_contract_met"])
        # The pre-fix OS can visually route GET_CONTENT to PhotoPicker by platform policy.
        # Do not treat that as an app-originated PICK_IMAGES call or alter the policy.
        if a.variant=="base":
            report["selection_status"]="not_requested_for_legacy_control"
        else:
            # Seed only two self-generated solid-color PNGs in disposable public emulated storage.
            # This standard developer fixture never grants storage/accessibility permissions.
            with tempfile.TemporaryDirectory() as tmp:
                folder="/sdcard/Pictures/DshGoRetro3706"
                shell("mkdir","-p",folder)
                for name,rgb in [("RETRO-RED.png",(255,0,0)),("RETRO-BLUE.png",(0,0,255))]:
                    path=pathlib.Path(tmp)/name
                    path.write_bytes(png(rgb))
                    adb("push",str(path),f"{folder}/{name}")
                    # Standard legacy scan request; some images ignore it. In that case fail
                    # closed with selection not established, not a fake callback.
                    shell("am","broadcast","-a","android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                          "-d",f"file://{folder}/{name}")
            def media_cells():
                current=picker_foreground()
                if not current: return None
                pkg=current.split("/",1)[0]
                matches={rect(n) for n in tree().iter("node") if n.get("package")==pkg
                         and n.get("resource-id","").endswith(":id/icon_thumbnail") and rect(n)}
                return sorted(matches,key=lambda p:(p[1],p[0])) if len(matches)==2 else None
            def add_button(count):
                current=picker_foreground()
                if not current: return None
                pkg=current.split("/",1)[0]
                matches={rect(n) for n in tree().iter("node") if n.get("package")==pkg
                         and n.get("resource-id","").endswith(":id/button_add")
                         and re.fullmatch(r"Add\s*\("+str(count)+r"\)",n.get("text",""),re.I) and rect(n)}
                return next(iter(matches)) if len(matches)==1 else None
            selected=launch_and_open("multi","RETRO_MULTI")
            cells=poll(media_cells,35)
            click(cells[0]); next_cells=poll(media_cells,12)
            if next_cells!=cells: raise Blocked("picker media bounds changed; cannot select unambiguously")
            click(cells[1]); click(poll(lambda:add_button(2),15))
            result=poll(lambda:read_result("multi"),25)
            if result["count"]!=2 or set(result["colors"].split(","))!={"red","blue"}:
                raise Blocked("two synthetic colors not returned")
            selected["result"]=result; report["selection"].append(selected)
            selected=launch_and_open("one","RETRO_ONE")
            click(poll(media_cells,25)[0])
            result=poll(lambda:read_result("one"),25)
            if result["count"]!=1 or result["colors"] not in {"red","blue"}:
                raise Blocked("one-slot synthetic result mismatch")
            selected["result"]=result; report["selection"].append(selected)
            report["selection_status"]="verified"
        report["verdict"]="verified"
    except (Blocked,sp.SubprocessError,ET.ParseError,ValueError) as error:
        report["verdict"]="blocked_or_failed"; report["reason"]=type(error).__name__
        if isinstance(error,Blocked): report["detail"]=str(error)
        if report.get("route_status")=="verified": report["selection_status"]="not_verified"
    finally:
        a.report.write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print(json.dumps(report,indent=2))
    return 0 if report["verdict"]=="verified" else 1

if __name__=="__main__":
    raise SystemExit(main())
