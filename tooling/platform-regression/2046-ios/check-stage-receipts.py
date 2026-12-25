#!/usr/bin/env python3
"""Reject incomplete/cancelled/timeout stages before accepting native evidence."""
import json
import math
from pathlib import Path
import sys

STAGES = (
    "xcode-version", "host-arch", "macos-version", "sdk-version", "simulator-inventory",
    "runtime-inventory", "simulator-boot", "verify-booted", "fresh-profile-boot", "flutter-sdk",
    "flutter-version", "flutter-machine", "xcodeproj-version", "l10n-merge", "pub-resolve",
    "l10n-generate", "dart-analyze", "native-owner", "flutter-config", "ui-target-config",
    "native-preflight", "build-for-testing", "verify-built-products", "fresh-profile-test",
    "test-without-building", "app-container-after-test", "xcresult-tests",
    "xcresult-attachments", "native-verdict",
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def assess(rows, subject):
    require(subject in ("baseline", "fixed"), "invalid historical subject")
    require(len(rows) == 2*len(STAGES), "missing/extra stage receipts (not a native verdict)")
    deadline = rows[0]["deadlineEpoch"]
    previous = None
    durations = {}
    for name, start, end in zip(STAGES, rows[::2], rows[1::2]):
        require(start["stage"] == end["stage"] == name and start["event"] == "started"
                and end["event"] == "finished", f"unexpected or out-of-order stage {name}")
        require(end["status"] == "exited", f"{name} did not exit normally")
        expected = (1,2) if name.startswith("fresh-profile-") else (
            (65,) if name=="test-without-building" and subject=="baseline" else (0,))
        require(end["exitCode"] in expected, f"{name} wrong exit code")
        start_epoch, finish_epoch = start["startEpoch"], end["endEpoch"]
        cap, elapsed = start["actualCapSeconds"], end["elapsedSeconds"]
        require(all(type(value) in (int,float) and math.isfinite(value) for value in (
            deadline, start_epoch, finish_epoch, cap, elapsed, start["requestedCapSeconds"], start["reserveSeconds"])),
            "nonfinite stage metric")
        require(start["deadlineEpoch"] == deadline and 0 < cap <= start["requestedCapSeconds"]
                and elapsed >= 0 and elapsed <= cap+2 and finish_epoch >= start_epoch
                and finish_epoch <= deadline+2, f"{name} invalid deadline/status")
        require(previous is None or start_epoch >= previous-2, "non-sequential stage intervals")
        previous=finish_epoch
        durations[name]=elapsed
    require(sum(n=="build-for-testing" for n in durations)==1
            and sum(n=="test-without-building" for n in durations)==1, "not one build and one test")
    return {"subject":subject,"stages":len(STAGES),"singleBuildForTesting":True,
            "testWithoutBuilding":True,"durationsSeconds":durations}


if __name__ == "__main__":
    try:
        rows=[json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines() if line.strip()]
        Path(sys.argv[3]).write_text(json.dumps(assess(rows,sys.argv[2]),indent=2,sort_keys=True)+"\n")
    except (KeyError, ValueError, TypeError, OSError) as e:
        raise SystemExit("INCONCLUSIVE: "+str(e)) from e
