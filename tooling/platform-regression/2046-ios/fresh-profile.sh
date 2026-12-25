#!/usr/bin/env bash
# Fail closed if the synthetic app is already present or simctl result is ambiguous.
set -euo pipefail
fixture="$(cd "$(dirname "$0")" && pwd)"
out="$1"; name="$2"; sim="$(cat "$out/simulator.txt")"
set +e
python3 "$fixture/stage.py" --out "$out" --name "$name" --cap 30 --stdout "$out/$name.stdout.log" --stderr "$out/$name.stderr.log" -- xcrun simctl get_app_container "$sim" io.github.ccch1mneyyy.dshgo data
status=$?
set -e
case "$status" in
  0) echo "Unexpected pre-existing app profile; preserved" >&2; exit 1 ;;
  1|2) ;;
  *) echo "Unable to prove simulator app absent (simctl status $status)" >&2; exit 1 ;;
esac
# A missing app returns POSIX not-found on simctl. An arbitrary nonzero
# result (transport, permissions, device unbooted) is not proof of absence.
grep -Eiq 'No such file or directory|not installed|application.*not found' "$out/$name.stderr.log" "$out/$name.stdout.log" || { echo "Ambiguous simctl app-container response; refusing to continue" >&2; exit 1; }
