#!/usr/bin/env bash
# CI-only isolated standard runner scope; scripts never read commands from stdin.
set -euo pipefail
exec </dev/null
expected_uid="$1"; expected_gid="$2"; expected_groups="$3"; expected_device="$4"; shift 4
export ANDROID_HOME="$1" ANDROID_SDK_ROOT="$1" JAVA_HOME="$2" RUNNER_TEMP="$3"
workspace="$4"; shift 4
IMAGE="$1"; API="$2"; VARIANT="$3"; SOURCE="$4"
cd "$workspace"
export PATH=/usr/bin:/bin
export LC_ALL=C
blocked() { echo "BLOCKED: $*" | tee evidence/blocker.txt; exit 1; }
test "$(id -u)" = "$expected_uid" && test "$(id -ru)" = "$expected_uid" && test "$expected_uid" != 0 || blocked 'emulator shell is not original unprivileged UID'
test "$(id -g)" = "$expected_gid" && test "$(id -rg)" = "$expected_gid" || blocked 'emulator shell primary GID differs'
actual_groups="$(id -G | tr ' ' '\n' | sort -nu | paste -sd, -)"
test "$actual_groups" = "$expected_groups" || blocked 'emulator shell group set differs'
test "$(stat -c '%d:%i:%t:%T:%u:%g:%a' /dev/kvm)" = "$expected_device" || blocked 'KVM device identity or mode differs'
test -c /dev/kvm && test -r /dev/kvm && test -w /dev/kvm || blocked 'unprivileged KVM access not established'
source harness/ci/retro3706/android-toolchain.sh
android_sdk_init
android_sdk_runtime_tools
android_sdk_activate_path /usr/bin:/bin
android_sdk_receipt > evidence/scoped-sdk-tools.txt
cmp evidence/sdk-tools.txt evidence/scoped-sdk-tools.txt
emu="$emulator_path"
test -x "$emu" && test ! -u "$emu" && test ! -g "$emu" || blocked 'normal non-setuid emulator executable required'
"$emu" -accel-check | tee evidence/accel.txt
grep -Eq '^KVM \(version [0-9]+\) is installed and usable\.?[[:space:]]*$' evidence/accel.txt || blocked 'official check did not confirm usable KVM'
printf '%s\n' "uid=$(id -u)" "gid=$(id -g)" "groups=$actual_groups" "device=$expected_device" > evidence/emulator-context.txt
export ANDROID_USER_HOME="$RUNNER_TEMP/android-user"
export ANDROID_AVD_HOME="$RUNNER_TEMP/android-avd"
test -f "$ANDROID_AVD_HOME/retro3706.ini" && test -f "$ANDROID_AVD_HOME/retro3706.avd/config.ini"
"$emu" -avd retro3706 -port 5554 -accel on -no-window -no-audio -no-snapshot -gpu swiftshader >"$RUNNER_TEMP/emulator.log" 2>&1 &
pid=$!
cleanup() {
  local status=$?
  trap - EXIT
  # Preserve only bounded stock-emulator startup errors on an incomplete run,
  # excluding possible credential/auth/key lines. Never save full logcat.
  if { test "$status" != 0 || ! grep -Fxq probe_completed evidence/boot-progress.txt 2>/dev/null; } &&
      test -r "$RUNNER_TEMP/emulator.log"; then
    tail -n 160 "$RUNNER_TEMP/emulator.log" |
      grep -Ei '(^|[[:space:]])(error|warn(ing)?|fatal|panic):' |
      grep -Eiv 'token|password|credential|authorization|auth|secret|(^|[^a-z])key([^a-z]|$)' |
      cut -c1-500 > evidence/emulator-startup-errors.txt || true
  fi
  timeout 20 "$adb_path" -s emulator-5554 emu kill </dev/null >/dev/null 2>&1 || kill "$pid" 2>/dev/null || true
  exit "$status"
}
trap cleanup EXIT
phase() { printf '%s\n' "$1" | tee -a evidence/boot-progress.txt; }
test ! -e evidence/boot-progress.txt && test ! -e evidence/result.json
# Verify the actual process only after exec of the canonical stock
# SDK launcher or one of its expected x86_64 QEMU executable paths.
emulator_dir="$(readlink -f "$ANDROID_HOME/emulator")"
canonical_launcher="$(readlink -f "$emu")"
stock_qemu="$emulator_dir/qemu/linux-x86_64/qemu-system-x86_64"
stock_headless="$stock_qemu-headless"
check_official_exe() {
  local actual="$1" candidate
  test -n "$actual" || return 1
  for candidate in "$canonical_launcher" "$stock_qemu" "$stock_headless"; do
    if test -f "$candidate" && test "$actual" = "$(readlink -f "$candidate")"; then
      case "$actual" in "$emulator_dir"/*) test ! -u "$actual" && test ! -g "$actual"; return $?;; esac
    fi
  done
  return 1
}
verify_emulator_process() {
  local actual process_groups
  actual="$(readlink -f "/proc/$pid/exe" || true)"
  check_official_exe "$actual" || blocked 'not the expected actual SDK emulator executable'
  test -r "/proc/$pid/status" || blocked 'normal launched emulator process exited'
  awk -v uid="$expected_uid" -v gid="$expected_gid" '
    /^Uid:/ {for(i=2;i<=5;i++) if($i!=uid) exit 1; uid_ok=1}
    /^Gid:/ {for(i=2;i<=5;i++) if($i!=gid) exit 1; gid_ok=1}
    /^CapEff:/ {if($2 !~ /^0+$/) exit 1; cap_ok=1}
    END {if(!uid_ok || !gid_ok || !cap_ok) exit 1}
  ' "/proc/$pid/status" || blocked 'launched emulator process identity differs'
  process_groups="$({ awk '/^Groups:/ {for(i=2;i<=NF;i++) print $i}' "/proc/$pid/status"; printf '%s\n' "$expected_gid"; } | sort -nu | paste -sd, -)"
  test "$process_groups" = "$expected_groups" || blocked 'launched emulator process group set differs'
  printf '%s\n' "check=$1" "launched_executable=${actual#"$emulator_dir"/}" "launched_process_verified_uid=$expected_uid" "launched_process_verified_gid=$expected_gid" "launched_process_groups=$process_groups" >> evidence/emulator-context.txt
}
emulator_exe=
for ((attempt=0; attempt<50; attempt++)); do
  kill -0 "$pid" 2>/dev/null || blocked 'normal launched emulator process exited'
  process_exe="$(readlink -f "/proc/$pid/exe" || true)"
  if check_official_exe "$process_exe"; then emulator_exe="$process_exe"; break; fi
  sleep 0.2
done
test -n "$emulator_exe" || blocked 'launched child did not exec the normal SDK emulator'
verify_emulator_process after_exec
phase after_exec
timeout 180 "$adb_path" -s emulator-5554 wait-for-device </dev/null
phase adb_connected
timeout 240 /bin/bash -c 'until [ "$("$1" -s emulator-5554 shell -n getprop sys.boot_completed | tr -d "\r")" = 1 ]; do sleep 3; done' _ "$adb_path" </dev/null
boot_completed="$("$adb_path" -s emulator-5554 shell -n getprop sys.boot_completed | tr -d "\r")"
boot_api="$("$adb_path" -s emulator-5554 shell -n getprop ro.build.version.sdk | tr -d "\r")"
boot_abi="$("$adb_path" -s emulator-5554 shell -n getprop ro.product.cpu.abi | tr -d "\r")"
boot_fingerprint="$("$adb_path" -s emulator-5554 shell -n getprop ro.build.fingerprint | tr -d "\r")"
test "$boot_completed" = 1 && test "$boot_api" = "$API" && test "$boot_abi" = x86_64 && test -n "$boot_fingerprint" || blocked 'Android boot properties not verified'
verify_emulator_process after_boot
test "$(stat -c '%d:%i:%t:%T:%u:%g:%a' /dev/kvm)" = "$expected_device" || blocked 'KVM device identity or mode changed after boot'
printf '%s\n' 'serial=emulator-5554' "boot_completed=$boot_completed" "api=$boot_api" "abi=$boot_abi" "fingerprint=$boot_fingerprint" > evidence/boot-platform.txt
phase boot_verified
apk=source/app/build/app/outputs/flutter-apk/app-x64-debug.apk
# Same package bytes and same SDK sibling confirmed after boot, before install.
(cd source/app && sha256sum -c ../../evidence/apk-sha256.txt)
aapt2="$(android_sdk_checked_exe "${aapt_path%/*}/aapt2")"
"$aapt2" version > evidence/scoped-aapt2.txt 2>&1
cmp evidence/aapt2.txt evidence/scoped-aapt2.txt
"$aapt2" dump xmltree --file AndroidManifest.xml "$apk" > evidence/scoped-apk-manifest.xmltree
cmp evidence/apk-manifest.xmltree evidence/scoped-apk-manifest.xmltree
/usr/bin/python3 -B harness/ci/retro3706/android_launcher.py manifest evidence/scoped-apk-manifest.xmltree > evidence/scoped-apk-package.txt
cmp evidence/apk-package.txt evidence/scoped-apk-package.txt
pkg="$(sed -n 's/^package=//p' evidence/apk-package.txt)"
activity="$(sed -n 's/^activity=//p' evidence/apk-package.txt)"
target="$(sed -n 's/^target=//p' evidence/apk-package.txt)"
test -n "$pkg" && test -n "$activity" && test -n "$target" || blocked 'missing verified packaged launcher identity'
"$adb_path" -s emulator-5554 install "$apk" </dev/null | tee evidence/install.txt
tr -d "\r" < evidence/install.txt | grep -Fxq Success
phase apk_installed
# Only the actual ordinary installed PackageManager may select the launchable
# alias. Do not enable/disable components or fall back to direct MainActivity.
"$adb_path" -s emulator-5554 shell -n cmd package resolve-activity --brief --user 0 -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p "$pkg" | tr -d "\r" > evidence/pm-resolve.txt
"$adb_path" -s emulator-5554 shell -n pm list packages -U --user 0 "$pkg" | tr -d "\r" > evidence/pm-uids.txt
/usr/bin/python3 -B harness/ci/retro3706/android_launcher.py installed evidence/apk-package.txt evidence/pm-resolve.txt evidence/pm-uids.txt > evidence/installed-launcher.txt
uid="$(sed -n 's/^uid=//p' evidence/installed-launcher.txt)"
test -n "$uid" || blocked 'missing installed launcher UID'
phase launcher_resolved
# probe.py uses subprocess("adb"), verified above from this process PATH.
phase probe_started
/usr/bin/python3 -B harness/ci/retro3706/probe.py --serial emulator-5554 --package "$pkg" --activity "$activity" --target "$target" --expected-uid "$uid" --variant "$VARIANT" --api "$API" --source "$SOURCE" --report evidence/result.json </dev/null
test -s evidence/result.json
phase probe_completed
