#!/usr/bin/env bash
# CI-only isolated checkout, no deploy/signing/key/model, one simulator.
set -euo pipefail
subject="$1"; expected="$2"; fixture="$(cd "$3" && pwd)"; out="$4"; kind="$5"
mkdir -p "$out"; out="$(cd "$out" && pwd)"
cd "$subject"
test "$(git rev-parse HEAD)" = "$expected"
git status --porcelain --untracked-files=all | tee "$out/source-status-before.txt"
test ! -s "$out/source-status-before.txt"
git rev-parse HEAD | tee "$out/source-commit.txt"
git rev-parse HEAD^{tree} | tee "$out/source-tree.txt"
case "$kind" in
  baseline) test "$(cat "$out/source-tree.txt")" = e3147fbf259c3d398ad486ff0bf521f64e7ab213 ;;
  fixed) test "$(cat "$out/source-tree.txt")" = 6995af0b76a8ad591a524077e29da0fa6a26f0b3 ;;
  *) exit 1 ;;
esac
(cd "$fixture"; shasum -a 256 *.{dart,swift,rb,py,sh,md}) > "$out/fixture-sha256.txt"
PYTHONDONTWRITEBYTECODE=1 python3 -B "$fixture/test-check-results.py" 2>&1 | tee "$out/gate-self-tests.log"
sw_vers | tee "$out/macos.txt"
xcodebuild -version | tee "$out/xcode.txt"
flutter --version | tee "$out/flutter.txt"
flutter --version --machine > "$out/flutter-machine.json"
ruby -rxcodeproj -e 'puts Xcodeproj::VERSION' > "$out/xcodeproj-version.txt"
test "$(cat "$out/xcodeproj-version.txt")" = 1.28.1
test "$(uname -m)" = x86_64
test "$(xcrun --sdk iphonesimulator --show-sdk-version)" = 26.5
cp "$fixture/focus_686_main.dart" app/test/ios_tour/
python3 app/tool/l10n_merge.py --no-gen
cd app
flutter pub get --enforce-lockfile
flutter gen-l10n
flutter analyze test/ios_tour/focus_686_main.dart 2>&1 | tee "$out/dart-analyze.log"
# Existing official no-engine simulator tour build path; this is not a release.
test ! -f ios/Engine/.ready
export FLUTTER_XCODE_ARCHS=x86_64
bash ../tooling/ios/build.sh --simulator --debug -t test/ios_tour/focus_686_main.dart 2>&1 | tee "$out/build.log"
test ! -f build/ios/iphonesimulator/Runner.app/dsh-runtime/runtime.zip
mkdir -p ios/Focus686UITests
cp "$fixture/Focus686Tests.swift" ios/Focus686UITests/
ruby "$fixture/add-ui-target.rb" ios/Runner.xcodeproj
# Pin the exact runtime and phone model for BOTH Intel subjects; no fallback
# to an unlike simulator or ARM64 runner. This is the same device profile as v1.
xcrun simctl list devices available -j > "$out/available-simulators.json"
xcrun simctl list runtimes -j > "$out/simulator-runtimes.json"
sim="$(python3 - "$out" <<'PY'
from pathlib import Path
import json,sys
out=Path(sys.argv[1]); devices=json.loads((out/'available-simulators.json').read_text())['devices']
runtime='com.apple.CoreSimulator.SimRuntime.iOS-26-5'; model='iPhone 17 Pro'; dtype='com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro'
matching=[d for d in devices.get(runtime,[]) if d.get('isAvailable') and d.get('name')==model and d.get('deviceTypeIdentifier')==dtype]
if not matching: raise SystemExit('Exact paired Intel simulator profile unavailable')
print(sorted(d['udid'] for d in matching)[0])
PY
)"
printf '%s\n' "$sim" > "$out/simulator.txt"
xcrun lipo -archs build/ios/iphonesimulator/Runner.app/Runner > "$out/app-arch.txt"
xcrun --sdk iphonesimulator --show-sdk-version > "$out/sdk-version.txt"
uname -m > "$out/host-arch.txt"
python3 - "$out" <<'PY'
from pathlib import Path
import json,sys
out=Path(sys.argv[1]); read=lambda n:(out/n).read_text().strip()
f=json.loads((out/'flutter-machine.json').read_text())
runtimes=json.loads((out/'simulator-runtimes.json').read_text())['runtimes']
rt=[r for r in runtimes if r.get('identifier')=='com.apple.CoreSimulator.SimRuntime.iOS-26-5' and r.get('isAvailable')]
assert len(rt)==1 and rt[0]['version']=='26.5' and rt[0]['buildversion'] and 'x86_64' in rt[0]['supportedArchitectures']
runtime=rt[0]
assert read('host-arch.txt')==read('app-arch.txt')=='x86_64'
assert read('xcode.txt')=='Xcode 26.6\nBuild version 17F113' and read('sdk-version.txt')=='26.5'
assert f['frameworkVersion']=='3.47.7' and f['frameworkRevision']=='abaf9c523780a608bd46686fd5e53740a07077f8' and f['dartSdkVersion']=='3.13.5'
identity={'hostArch':read('host-arch.txt'),'appArch':read('app-arch.txt'),'xcode':read('xcode.txt'),'sdk':read('sdk-version.txt'),'runtime':'com.apple.CoreSimulator.SimRuntime.iOS-26-5','model':'iPhone 17 Pro','deviceType':'com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro','flutter':f['frameworkVersion'],'frameworkRevision':f['frameworkRevision'],'dart':f['dartSdkVersion'],'xcodeproj':read('xcodeproj-version.txt'),'runtimeBuild':runtime['buildversion'],'runtimeVersion':runtime['version'],'macOS':read('macos.txt')}
(out/'platform-identity.json').write_text(json.dumps(identity,sort_keys=True,indent=2)+'\n')
PY
# Inspect Xcode's REAL resolved settings, not only raw PBX project values.
# Deliberately before XCTest execution: no empty output bundle, wrong loader,
# architecture mismatch or incorrect test target can count as a regression.
resolved="$RUNNER_TEMP/686-resolved-ui-test-settings.json"
xcodebuild -project ios/Runner.xcodeproj -target Focus686UITests -configuration Debug \
  -sdk iphonesimulator -showBuildSettings -json ARCHS=x86_64 CODE_SIGNING_ALLOWED=NO > "$resolved"
python3 "$fixture/verify-test-build-settings.py" "$resolved" "$out/native-product.json"
# The keyboard itself is a native acceptance gate, not a Flutter test stub.
# A fresh CI-hosted simulator must use the software keyboard; no device data.
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool NO
defaults read com.apple.iphonesimulator ConnectHardwareKeyboard > "$out/hardware-keyboard-preference.txt"
xcrun simctl bootstatus "$sim" -b
# Start with exactly one clean installation of this synthetic test app in a
# fresh hosted runner. No user device or application content is addressed.
if xcrun simctl get_app_container "$sim" io.github.ccch1mneyyy.dshgo data >/dev/null 2>&1; then
  echo "Unexpected pre-existing app profile; preserved" >&2; exit 1
fi
xcrun simctl install "$sim" build/ios/iphonesimulator/Runner.app
trap 'xcrun simctl uninstall "$sim" io.github.ccch1mneyyy.dshgo >/dev/null 2>&1 || true' EXIT
container="$(xcrun simctl get_app_container "$sim" io.github.ccch1mneyyy.dshgo data)"
test ! -e "$container/tmp/dsh-686-focus.jsonl"
set +e
xcodebuild test -workspace ios/Runner.xcworkspace -scheme Focus686UITests \
  -configuration Debug -destination "id=$sim" -only-testing:Focus686UITests \
  -parallel-testing-enabled NO -maximum-concurrent-test-simulator-destinations 1 \
  -resultBundlePath "$out/native.xcresult" CODE_SIGNING_ALLOWED=NO ARCHS=x86_64 \
  "FLUTTER_TARGET=$PWD/test/ios_tour/focus_686_main.dart" 2>&1 | tee "$out/native.log"
status=${PIPESTATUS[0]}
set -e
printf '%s\n' "$status" > "$out/xcode-status.txt"
# Missing output is inconclusive (never silently converted into expected red).
container="$(xcrun simctl get_app_container "$sim" io.github.ccch1mneyyy.dshgo data)"
cp "$container/tmp/dsh-686-focus.jsonl" "$out/focus-trace.jsonl"
xcrun xcresulttool get test-results tests --path "$out/native.xcresult" > "$out/tests.json"
xcrun xcresulttool export attachments --path "$out/native.xcresult" --output-path "$out/attachments"
python3 "$fixture/check-results.py" --subject "$kind" --tests "$out/tests.json" --attachments "$out/attachments" \
  --trace "$out/focus-trace.jsonl" --xcode-status "$status" | tee "$out/verdict.json"
# Native project modifications are confined to this temporary build checkout.
git diff --name-only HEAD -- lib pubspec.yaml pubspec.lock | tee "$out/production-changes.txt"
test ! -s "$out/production-changes.txt"
