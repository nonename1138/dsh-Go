# Shared SDK path resolver for the install/build shell and the refreshed
# ordinary runner shell. It only locates/validates tools; no privilege changes.
# shellcheck shell=bash

android_sdk_fail() {
  printf 'Android SDK preflight: %s\n' "$*" >&2
  return 1
}

android_sdk_checked_exe() {
  local requested="$1" actual
  test -f "$requested" && test -x "$requested" || {
    android_sdk_fail "required executable missing: $requested"; return 1;
  }
  actual="$(readlink -f -- "$requested")" || return 1
  test ! -u "$actual" && test ! -g "$actual" || {
    android_sdk_fail "unexpected setuid/setgid SDK tool: $requested"; return 1;
  }
  case "$actual" in
    "$ANDROID_HOME"/*) printf '%s\n' "$actual";;
    *) android_sdk_fail "executable resolves outside SDK root: $requested"; return 1;;
  esac
}

android_sdk_init() {
  local sdk_root java_root current_root candidate
  local -a dirs
  test -n "${ANDROID_HOME:-}" && test -d "$ANDROID_HOME" || {
    android_sdk_fail 'ANDROID_HOME missing or not a directory'; return 1;
  }
  sdk_root="$(readlink -f -- "$ANDROID_HOME")" || return 1
  if test -n "${ANDROID_SDK_ROOT:-}"; then
    current_root="$(readlink -f -- "$ANDROID_SDK_ROOT")" || return 1
    test "$current_root" = "$sdk_root" || {
      android_sdk_fail 'ANDROID_HOME and ANDROID_SDK_ROOT differ'; return 1;
    }
  fi
  test -n "${JAVA_HOME:-}" && test -x "$JAVA_HOME/bin/java" || {
    android_sdk_fail 'JAVA_HOME/bin/java missing'; return 1;
  }
  java_root="$(readlink -f -- "$JAVA_HOME")" || return 1
  # These canonical paths are also written to GitHub step environment files.
  case "$sdk_root:$java_root" in *$'\n'*|*$'\r'*) android_sdk_fail 'unexpected newline in root paths'; return 1;; esac
  case "$sdk_root" in *:*) android_sdk_fail 'colon in SDK root'; return 1;; esac
  case "$java_root" in *:*) android_sdk_fail 'colon in Java root'; return 1;; esac
  export ANDROID_HOME="$sdk_root" ANDROID_SDK_ROOT="$sdk_root" JAVA_HOME="$java_root"
  # Prefer the SDK's own latest pair. If absent, select the highest versioned
  # installed pair inside this same SDK, never a PATH alias from a different SDK.
  candidate="$sdk_root/cmdline-tools/latest/bin"
  if ! { test -x "$candidate/sdkmanager" && test -x "$candidate/avdmanager"; }; then
    mapfile -t dirs < <(printf '%s\n' "$sdk_root"/cmdline-tools/[0-9]*/bin | sort -Vr)
    candidate=
    local dir
    for dir in "${dirs[@]}"; do
      if test -x "$dir/sdkmanager" && test -x "$dir/avdmanager"; then candidate="$dir"; break; fi
    done
  fi
  test -n "$candidate" || { android_sdk_fail 'matching sdkmanager/avdmanager pair absent'; return 1; }
  sdkmanager_path="$(android_sdk_checked_exe "$candidate/sdkmanager")" || return 1
  avdmanager_path="$(android_sdk_checked_exe "$candidate/avdmanager")" || return 1
  cmdline_bin="$(readlink -f -- "$candidate")" || return 1
  test "${sdkmanager_path%/*}" = "$cmdline_bin" && test "${avdmanager_path%/*}" = "$cmdline_bin" || {
    android_sdk_fail 'sdkmanager/avdmanager do not belong to the selected command-line-tools pair'; return 1;
  }
  test -r "$cmdline_bin/../source.properties" || {
    android_sdk_fail 'command-line-tools package metadata missing'; return 1;
  }
}

android_sdk_runtime_tools() {
  local candidate
  local -a candidates
  adb_path="$(android_sdk_checked_exe "$ANDROID_HOME/platform-tools/adb")" || return 1
  emulator_path="$(android_sdk_checked_exe "$ANDROID_HOME/emulator/emulator")" || return 1
  # aapt is in the versioned Build Tools package, not platform-tools.
  # Choose the highest installed version that contains an executable aapt.
  mapfile -t candidates < <(printf '%s\n' "$ANDROID_HOME"/build-tools/[0-9]*/aapt | sort -Vr)
  candidate=
  local entry
  for entry in "${candidates[@]}"; do
    if test -x "$entry"; then candidate="$entry"; break; fi
  done
  test -n "$candidate" || { android_sdk_fail 'installed build-tools/aapt absent'; return 1; }
  aapt_path="$(android_sdk_checked_exe "$candidate")" || return 1
  test -r "$ANDROID_HOME/platform-tools/source.properties" &&
    test -r "$ANDROID_HOME/emulator/source.properties" &&
    test -r "${aapt_path%/*}/source.properties" || {
      android_sdk_fail 'installed Android package metadata missing'; return 1;
  }
}

android_sdk_activate_path() {
  # In the Actions shell the suffix is the already configured build-tool PATH;
  # in the refreshed emulator shell it is strictly /usr/bin:/bin.
  local tail="$1" resolved
  export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$cmdline_bin:$ANDROID_HOME/emulator:${aapt_path%/*}:$tail"
  hash -r
  # probe.py intentionally remains byte-identical; subprocess("adb") inherits
  # this PATH, proven to resolve the same checked SDK binary.
  resolved="$(type -P adb)" || return 1
  test "$(readlink -f -- "$resolved")" = "$adb_path" || {
    android_sdk_fail 'Python child PATH would resolve a different adb'; return 1;
  }
}

android_sdk_receipt() {
  printf '%s\n' "sdk_root=$ANDROID_HOME" "java_root=$JAVA_HOME" \
    "sdkmanager=$sdkmanager_path" "avdmanager=$avdmanager_path" "adb=$adb_path" \
    "emulator=$emulator_path" "aapt=$aapt_path"
  local package
  for package in "$cmdline_bin/.." "$ANDROID_HOME/platform-tools" "$ANDROID_HOME/emulator" "${aapt_path%/*}"; do
    grep -E '^Pkg.Revision[[:space:]]*=' "$package/source.properties"
  done
}
