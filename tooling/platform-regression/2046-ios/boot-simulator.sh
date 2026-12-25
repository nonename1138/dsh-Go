#!/usr/bin/env bash
# Run before Flutter SDK download or Rust build; no heavy background jobs.
set -euo pipefail
fixture="$(cd "$(dirname "$0")" && pwd)"
out="$1"; mkdir -p "$out"; out="$(cd "$out" && pwd)"
run() { python3 "$fixture/stage.py" --out "$out" "$@"; }
run --name xcode-version --cap 30 --stdout "$out/xcode.txt" --stderr "$out/xcode-version.stderr.log" -- xcodebuild -version
run --name host-arch --cap 10 --stdout "$out/host-arch.txt" -- uname -m
run --name macos-version --cap 10 --stdout "$out/macos.txt" -- sw_vers
run --name sdk-version --cap 30 --stdout "$out/sdk-version.txt" -- xcrun --sdk iphonesimulator --show-sdk-version
run --name simulator-inventory --cap 60 --stdout "$out/available-simulators.json" --stderr "$out/simulator-inventory.stderr.log" -- xcrun simctl list devices available -j
run --name runtime-inventory --cap 60 --stdout "$out/simulator-runtimes.json" --stderr "$out/runtime-inventory.stderr.log" -- xcrun simctl list runtimes -j
python3 - "$out" <<'PY'
from pathlib import Path
import json,sys
out=Path(sys.argv[1]); read=lambda f:(out/f).read_text().strip()
assert read("xcode.txt")=="Xcode 26.6\nBuild version 17F113" and read("host-arch.txt")=="x86_64" and read("sdk-version.txt")=="26.5"
runtime="com.apple.CoreSimulator.SimRuntime.iOS-26-5"; model="iPhone 17 Pro"; dtype="com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro"
runtimes=json.loads((out/"simulator-runtimes.json").read_text())["runtimes"]
selected=[r for r in runtimes if r.get("identifier")==runtime and r.get("isAvailable")]
assert len(selected)==1 and selected[0]["version"]=="26.5" and selected[0]["buildversion"]=="23F77" and "x86_64" in selected[0]["supportedArchitectures"]
r=selected[0]
devices=json.loads((out/"available-simulators.json").read_text())["devices"]
eligible=sorted((d for d in devices.get(runtime,[]) if d.get("isAvailable") and d.get("deviceTypeIdentifier")==dtype and d.get("name")==model),key=lambda d:d["udid"])
assert eligible,"Exact paired Intel iPhone 17 Pro / iOS 26.5 unavailable"
d=eligible[0]
(out/"simulator.txt").write_text(d["udid"]+"\n")
(out/"selected-simulator.json").write_text(json.dumps({"runtime":runtime,"model":model,"deviceType":dtype,"runtimeVersion":r["version"],"runtimeBuild":r["buildversion"],"initialState":d["state"]},sort_keys=True,indent=2)+"\n")
PY
sim="$(cat "$out/simulator.txt")"
# Actual baseline boot took 4m41s; bound at 6min, before costly downloads/build.
run --name simulator-boot --cap 360 -- xcrun simctl bootstatus "$sim" -b
# Actual v3 Intel pair finished boot but the separate query emitted no bytes before 30s.
# Bound one unchanged identity check at 90s within the same 45m/50m deadlines.
run --name verify-booted --cap 90 --stdout "$out/booted-simulators.json" --stderr "$out/verify-booted.stderr.log" -- xcrun simctl list devices booted -j
python3 - "$out" <<'PY'
from pathlib import Path
import json,sys
out=Path(sys.argv[1]);sel=json.loads((out/"selected-simulator.json").read_text())
udid=(out/"simulator.txt").read_text().strip()
dev=json.loads((out/"booted-simulators.json").read_text())["devices"].get(sel["runtime"],[])
match=[d for d in dev if d.get("udid")==udid and d.get("state")=="Booted" and d.get("isAvailable") and d.get("deviceTypeIdentifier")==sel["deviceType"]]
assert len(match)==1,"Exact simulator did not reach Booted"
(out/"boot-receipt.json").write_text(json.dumps({"booted":True,"runtime":sel["runtime"],"runtimeBuild":sel["runtimeBuild"],"runtimeVersion":sel["runtimeVersion"],"model":sel["model"],"deviceType":sel["deviceType"]},sort_keys=True,indent=2)+"\n")
PY
bash "$fixture/fresh-profile.sh" "$out" fresh-profile-boot
