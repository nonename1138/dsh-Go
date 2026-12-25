#!/usr/bin/env bash
# CI-only isolated checkout, no deploy/signing/key/model, one simulator.
set -euo pipefail
subject="$1"; expected="$2"; fixture="$(cd "$3" && pwd)"; out="$4"; kind="$5"
mkdir -p "$out"; out="$(cd "$out" && pwd)"
cd "$subject"
test "$(git rev-parse HEAD)" = "$expected"
git status --porcelain --untracked-files=no | tee "$out/source-status-before.txt"
test ! -s "$out/source-status-before.txt"
git rev-parse HEAD | tee "$out/source-commit.txt"
git rev-parse HEAD^{tree} | tee "$out/source-tree.txt"
case "$kind" in
  baseline) test "$(cat "$out/source-tree.txt")" = e3147fbf259c3d398ad486ff0bf521f64e7ab213 ;;
  fixed) test "$(cat "$out/source-tree.txt")" = 8d4aa3d590fcd7544dfca3d77dff4e45bf40d336 ;;
  *) exit 1 ;;
esac
(cd "$fixture"; shasum -a 256 *.{dart,swift,rb,py,sh}) > "$out/fixture-sha256.txt"
sw_vers | tee "$out/macos.txt"
xcodebuild -version | tee "$out/xcode.txt"
flutter --version | tee "$out/flutter.txt"
cp "$fixture/gesture_2046_main.dart" app/test/ios_tour/
python3 app/tool/l10n_merge.py --no-gen
cd app
flutter pub get --enforce-lockfile
flutter gen-l10n
flutter analyze test/ios_tour/gesture_2046_main.dart 2>&1 | tee "$out/dart-analyze.log"
# Existing official no-engine simulator tour build path; this is not a release.
bash ../tooling/ios/build.sh --simulator --debug -t test/ios_tour/gesture_2046_main.dart 2>&1 | tee "$out/build.log"
mkdir -p ios/Gesture2046UITests
cp "$fixture/Gesture2046Tests.swift" ios/Gesture2046UITests/
ruby "$fixture/add-ui-target.rb" ios/Runner.xcodeproj
sim="$(python3 ../tooling/ios/engine-smoke/pick-simulator.py)"
xcrun simctl list devices available -j > "$out/available-simulators.json"
printf '%s\n' "$sim" > "$out/simulator.txt"
xcrun simctl list runtimes -j > "$out/simulator-runtimes.json"
xcrun simctl bootstatus "$sim" -b
# Start with exactly one clean installation of this synthetic test app in a
# fresh hosted runner. No user device or application content is addressed.
xcrun simctl install "$sim" build/ios/iphonesimulator/Runner.app
container="$(xcrun simctl get_app_container "$sim" io.github.ccch1mneyyy.dshgo data)"
test ! -e "$container/tmp/dsh-2046-native-pointer.jsonl"
set +e
xcodebuild test -workspace ios/Runner.xcworkspace -scheme Gesture2046UITests \
  -configuration Debug -destination "id=$sim" -only-testing:Gesture2046UITests \
  -parallel-testing-enabled NO -maximum-concurrent-test-simulator-destinations 1 \
  -resultBundlePath "$out/native.xcresult" CODE_SIGNING_ALLOWED=NO \
  "FLUTTER_TARGET=$PWD/test/ios_tour/gesture_2046_main.dart" 2>&1 | tee "$out/native.log"
status=${PIPESTATUS[0]}
set -e
printf '%s\n' "$status" > "$out/xcode-status.txt"
# Missing output is inconclusive (never silently converted into expected red).
container="$(xcrun simctl get_app_container "$sim" io.github.ccch1mneyyy.dshgo data)"
cp "$container/tmp/dsh-2046-native-pointer.jsonl" "$out/pointers.jsonl"
xcrun xcresulttool get test-results tests --path "$out/native.xcresult" > "$out/tests.json"
xcrun xcresulttool export attachments --path "$out/native.xcresult" --output-path "$out/attachments"
python3 "$fixture/check-results.py" --subject "$kind" --tests "$out/tests.json" --attachments "$out/attachments" \
  --pointers "$out/pointers.jsonl" --xcode-status "$status" | tee "$out/verdict.json"
# Native project modifications are confined to this temporary build checkout.
git diff --name-only HEAD -- lib pubspec.yaml pubspec.lock | tee "$out/production-changes.txt"
test ! -s "$out/production-changes.txt"
