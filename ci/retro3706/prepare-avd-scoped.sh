#!/usr/bin/env bash
# CI-only isolated standard runner scope; scripts never read commands from stdin.
set -euo pipefail
exec </dev/null
expected_uid="$1"; expected_gid="$2"; expected_groups="$3"; expected_device="$4"; shift 4
export ANDROID_HOME="$1" ANDROID_SDK_ROOT="$1" JAVA_HOME="$2" RUNNER_TEMP="$3"
workspace="$4"; shift 4
IMAGE="$1"
cd "$workspace"
export PATH=/usr/bin:/bin
export LC_ALL=C
blocked() { echo "BLOCKED: $*" | tee evidence/blocker.txt; exit 1; }
test "$(id -u)" = "$expected_uid" && test "$(id -ru)" = "$expected_uid" && test "$expected_uid" != 0 || blocked 'preflight shell is not original unprivileged UID'
test "$(id -g)" = "$expected_gid" && test "$(id -rg)" = "$expected_gid" || blocked 'preflight shell primary GID differs'
actual_groups="$(id -G | tr ' ' '\n' | sort -nu | paste -sd, -)"
test "$actual_groups" = "$expected_groups" || blocked 'preflight shell group set differs'
grep -Eq '^CapEff:[[:space:]]+0+$' "/proc/$$/status" || blocked 'preflight shell has effective capabilities'
test "$(stat -c '%d:%i:%t:%T:%u:%g:%a' /dev/kvm)" = "$expected_device" || blocked 'KVM device identity or mode differs'
test -c /dev/kvm && test -r /dev/kvm && test -w /dev/kvm || blocked 'unprivileged KVM access not established'
source harness/ci/retro3706/android-toolchain.sh
android_sdk_init
android_sdk_runtime_tools
android_sdk_activate_path /usr/bin:/bin
android_sdk_receipt > evidence/prebuild-sdk-tools.txt
cmp evidence/sdk-tools.txt evidence/prebuild-sdk-tools.txt
test -x "$emulator_path" && test ! -u "$emulator_path" && test ! -g "$emulator_path" || blocked 'normal non-setuid emulator executable required'
"$emulator_path" -accel-check | tee evidence/prebuild-accel.txt
grep -Eq '^KVM \(version [0-9]+\) is installed and usable\.?[[:space:]]*$' evidence/prebuild-accel.txt || blocked 'official check did not confirm usable KVM'
export ANDROID_USER_HOME="$RUNNER_TEMP/android-user"
export ANDROID_AVD_HOME="$RUNNER_TEMP/android-avd"
mkdir -p "$ANDROID_USER_HOME" "$ANDROID_AVD_HOME"
printf 'no\n' | "$avdmanager_path" create avd -n retro3706 -k "$IMAGE" --device pixel
test -f "$ANDROID_AVD_HOME/retro3706.ini" && test -f "$ANDROID_AVD_HOME/retro3706.avd/config.ini"
"$emulator_path" -list-avds > evidence/prebuild-avds.txt
grep -Fxq 'retro3706' evidence/prebuild-avds.txt
test "$(stat -c '%d:%i:%t:%T:%u:%g:%a' /dev/kvm)" = "$expected_device" || blocked 'KVM device changed during preflight'
printf '%s\n' "uid=$(id -u)" "gid=$(id -g)" "groups=$actual_groups" "device=$expected_device" > evidence/prebuild-context.txt
printf "%s\n" prebuild_verified > evidence/prebuild-completed.txt
