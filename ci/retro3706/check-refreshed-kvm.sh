#!/usr/bin/env bash
# CI-only isolated standard runner scope; scripts never read commands from stdin.
set -euo pipefail
exec </dev/null
test "$(id -u)" = "$1" && test "$(id -ru)" = "$1" && test "$1" != 0 || exit 1
test "$(id -g)" = "$2" && test "$(id -rg)" = "$2" || exit 1
actual="$(id -G | tr ' ' '\n' | sort -nu | paste -sd, -)"
test "$actual" = "$3"
test "$(stat -c '%d:%i:%t:%T:%u:%g:%a' /dev/kvm)" = "$4"
test -c /dev/kvm && test -r /dev/kvm && test -w /dev/kvm || exit 1
printf "%s\n" original_nonroot_kvm_access_verified
