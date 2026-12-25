#!/usr/bin/env python3
"""Bound each disposable CI process; append receipts before/after work.

The job's existing 50-minute limit is not raised. A 45-minute work deadline
leaves the final five minutes for preserving incomplete evidence.
"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

WORK_SECONDS = 45 * 60


def append_receipt(path, record):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


def stage(out, name, cap, cmd, job_start, reserve=0, stdout=None, stderr=None):
    if re.fullmatch(r"[a-z][a-z0-9-]*", name) is None or not cmd:
        raise ValueError("Invalid stage name/command")
    if not (math.isfinite(cap) and cap > 0 and math.isfinite(reserve) and reserve >= 0):
        raise ValueError("Invalid stage cap/reserve")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    receipt = out / "stage-receipts.jsonl"
    if receipt.exists() and any(
        json.loads(line)["stage"] == name for line in receipt.read_text().splitlines()
    ):
        raise ValueError(f"Stage {name} already recorded; refusing silent retry")
    start_epoch, start_monotonic = time.time(), time.monotonic()
    if not math.isfinite(job_start) or job_start > start_epoch + 5:
        raise ValueError("Invalid workflow start timestamp")
    deadline = job_start + WORK_SECONDS
    allowed = min(cap, deadline - start_epoch - reserve)
    record = {
        "stage": name, "event": "started", "startEpoch": start_epoch,
        "deadlineEpoch": deadline, "requestedCapSeconds": cap,
        "reserveSeconds": reserve, "actualCapSeconds": max(0, allowed),
        "executable": Path(cmd[0]).name,
    }
    append_receipt(receipt, record)
    print(f"STAGE {name} start, cap {max(0, allowed):.1f}s", flush=True)
    exit_code, status = 124, "deadline"
    output = Path(stdout) if stdout else out / f"{name}.log"
    errors = Path(stderr) if stderr else None
    if allowed > 0:
        p = None
        try:
            with output.open("wb") as stream:
                error_stream = errors.open("wb") if errors else None
                try:
                    p = subprocess.Popen(
                        cmd, stdout=stream, stderr=error_stream or subprocess.STDOUT,
                        start_new_session=True,
                    )
                    try:
                        exit_code = p.wait(timeout=allowed)
                        status = "exited"
                    except subprocess.TimeoutExpired:
                        status = "timeout"
                        try:
                            os.killpg(p.pid, signal.SIGTERM)
                        except ProcessLookupError:
                            pass
                        try:
                            p.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            try:
                                os.killpg(p.pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                            p.wait(timeout=5)
                        exit_code = 124
                finally:
                    if error_stream:
                        error_stream.close()
        except OSError as e:
            status, exit_code = "spawn-error", 127
            print(f"STAGE {name}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    append_receipt(receipt, {
        "stage": name, "event": "finished", "status": status, "exitCode": exit_code,
        "endEpoch": time.time(), "elapsedSeconds": round(time.monotonic() - start_monotonic, 3),
    })
    print(f"STAGE {name} {status}, exit {exit_code}", flush=True)
    return exit_code if exit_code >= 0 else 128 - exit_code


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--cap", type=float, required=True)
    p.add_argument("--reserve", type=float, default=0)
    p.add_argument("--stdout", type=Path)
    p.add_argument("--stderr", type=Path)
    p.add_argument("command", nargs=argparse.REMAINDER)
    a = p.parse_args()
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    try:
        sys.exit(stage(a.out, a.name, a.cap, cmd, float(os.environ["NATIVE_JOB_START_EPOCH"]),
                       a.reserve, a.stdout, a.stderr))
    except (KeyError, ValueError, OSError) as exc:
        raise SystemExit(f"INCONCLUSIVE: {exc}") from exc


if __name__ == "__main__":
    main()
