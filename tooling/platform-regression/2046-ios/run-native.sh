#!/usr/bin/env bash
# CI-only no-engine isolated checkout. One build-for-testing, then native
# test-without-building the generated manifest (no duplicate app install/build).
set -euo pipefail
subject="$1"; expected="$2"; fixture="$(cd "$3" && pwd)"; out="$4"; kind="$5"
mkdir -p "$out"; out="$(cd "$out" && pwd)"
run() { python3 "$fixture/stage.py" --out "$out" "$@"; }
cd "$subject"
test "$(git rev-parse HEAD)" = "$expected"
git status --porcelain --untracked-files=all | tee "$out/source-status-before.txt"
test ! -s "$out/source-status-before.txt"
git rev-parse HEAD | tee "$out/source-commit.txt"
git rev-parse HEAD^{tree} | tee "$out/source-tree.txt"
case "$kind" in
  baseline) test "$(cat "$out/source-tree.txt")" = e3147fbf259c3d398ad486ff0bf521f64e7ab213 ;;
  fixed) test "$(cat "$out/source-tree.txt")" = 8d4aa3d590fcd7544dfca3d77dff4e45bf40d336 ;;
  *) exit 1 ;;
esac
(cd "$fixture"; shasum -a 256 *.{dart,swift,rb,py,sh}) > "$out/fixture-sha256.txt"
test -s "$out/boot-receipt.json"
sim="$(cat "$out/simulator.txt")"
run --name flutter-version --cap 30 --stdout "$out/flutter.txt" -- flutter --version
run --name flutter-machine --cap 30 --stdout "$out/flutter-machine.json" --stderr "$out/flutter-machine.stderr.log" -- flutter --version --machine
run --name xcodeproj-version --cap 20 --stdout "$out/xcodeproj-version.txt" -- ruby -rxcodeproj -e 'puts Xcodeproj::VERSION'
test "$(cat "$out/xcodeproj-version.txt")" = 1.28.1
test "$(cat "$out/host-arch.txt")" = x86_64
test "$(cat "$out/sdk-version.txt")" = 26.5
cp "$fixture/gesture_2046_main.dart" app/test/ios_tour/
run --name l10n-merge --cap 45 -- python3 app/tool/l10n_merge.py --no-gen
cd app
lock_before="$(shasum -a 256 pubspec.lock | awk '{print $1}')"
run --name pub-resolve --cap 180 -- flutter pub get --enforce-lockfile
run --name l10n-generate --cap 90 -- flutter gen-l10n
# Same strict fatal-info/fatal-warning policy. Locked get already ran, so do
# not resolve dependencies a second time (supported pinned Flutter option).
run --name dart-analyze --cap 180 -- flutter analyze --no-pub --fatal-infos --fatal-warnings test/ios_tour/gesture_2046_main.dart
test "$lock_before" = "$(shasum -a 256 pubspec.lock | awk '{print $1}')"
printf '%s\n' "$lock_before" > "$out/pubspec-lock-sha256.txt"

# Exact official native owner preparation remains intact, all source pins,
# three architecture slices, license verification and in-app opt-in preserved.
test ! -f ios/Engine/.ready
test ! -e build/ios/iphonesimulator/Runner.app
export FLUTTER_XCODE_ARCHS=x86_64
run --name native-owner --cap 900 -- bash ../tooling/ios/build-phone-self-runner.sh
# Flutter 3.47.7's configOnly path writes target config, resolves normal SPM/
# CocoaPods dependencies, then returns BEFORE an actual xcodebuild compile.
run --name flutter-config --cap 240 -- flutter build ios --simulator --debug --config-only --no-pub -t test/ios_tour/gesture_2046_main.dart
test ! -e build/ios/iphonesimulator/Runner.app
test "$lock_before" = "$(shasum -a 256 pubspec.lock | awk '{print $1}')"
python3 - "$out" <<'PY'
from pathlib import Path
import hashlib,json,sys
out=Path(sys.argv[1]); config=Path("ios/Flutter/Generated.xcconfig"); data=config.read_text()
values=dict(line.split("=",1) for line in data.splitlines() if "=" in line and not line.lstrip().startswith("//"))
actual=Path(values["FLUTTER_TARGET"].strip().strip('"'))
assert actual.resolve()==Path("test/ios_tour/gesture_2046_main.dart").resolve(), "Wrong generated Flutter entry point"
spm=Path("ios/Flutter/ephemeral/Packages/FlutterGeneratedPluginSwiftPackage/Package.swift")
assert spm.is_file(),"Historical project's generated SPM package absent"
assert Path("ios/Runner.xcworkspace/contents.xcworkspacedata").is_file()
podlock=Path("ios/Podfile.lock"); podmanifest=Path("ios/Pods/Manifest.lock")
if podlock.exists() or podmanifest.exists():
    assert podlock.is_file() and podmanifest.is_file() and podlock.read_bytes()==podmanifest.read_bytes()
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
(out/"config-only-receipt.json").write_text(json.dumps({"flutterTarget":actual.name,"generatedConfigSHA256":digest(config),"spmPackageSHA256":digest(spm),"podsLockSHA256":digest(podlock) if podlock.exists() else None,"runnerAppAbsent":not Path("build/ios/iphonesimulator/Runner.app").exists()},sort_keys=True,indent=2)+"\n")
PY

mkdir -p ios/Gesture2046UITests
cp "$fixture/Gesture2046Tests.swift" ios/Gesture2046UITests/
run --name ui-target-config --cap 40 -- ruby "$fixture/add-ui-target.rb" ios/Runner.xcodeproj
# Preserve the exact validated native UI target preflight and reuse the pinned
# Flutter tool's own SourcePackages cache path. No skip-validation flags.
spm_dir="$PWD/build/ios/SourcePackages"
resolved="$RUNNER_TEMP/2046-resolved-ui-test-settings.json"
run --name native-preflight --cap 120 --stdout "$resolved" --stderr "$out/native-preflight.log" -- xcrun xcodebuild \
  -project ios/Runner.xcodeproj -target Gesture2046UITests -configuration Debug \
  -sdk iphonesimulator -clonedSourcePackagesDirPath "$spm_dir" -showBuildSettings -json \
  ARCHS=x86_64 CODE_SIGNING_ALLOWED=NO
python3 "$fixture/verify-test-build-settings.py" "$resolved" "$out/native-product.json"

derived="$RUNNER_TEMP/2046-derived-v3"
test ! -e "$derived"
# This is the ONE app+XCTest build. Flutter's ordinary build also disables
# compiler index-store and CI port publication, and prefetches the SPM cache.
# Reserve seven minutes inside the same 45min work budget for actual testing.
run --name build-for-testing --cap 1080 --reserve 420 -- xcrun xcodebuild build-for-testing \
  -workspace ios/Runner.xcworkspace -scheme Gesture2046UITests \
  -configuration Debug -destination "id=$sim" -derivedDataPath "$derived" \
  -clonedSourcePackagesDirPath "$spm_dir" -resultBundlePath "$out/build.xcresult" \
  CODE_SIGNING_ALLOWED=NO ARCHS=x86_64 COMPILER_INDEX_STORE_ENABLE=NO \
  FLUTTER_SUPPRESS_ANALYTICS=true DISABLE_PORT_PUBLICATION=YES \
  "FLUTTER_TARGET=$PWD/test/ios_tour/gesture_2046_main.dart"

# Select only an actual generated test manifest from this unique build directory.
products="$derived/Build/Products"
run --name verify-built-products --cap 90 --stdout "$RUNNER_TEMP/2046-xctestrun-path.txt" --stderr "$out/verify-built-products.log" -- \
  python3 "$fixture/verify-xctestrun.py" "$products" Gesture2046UITests io.github.ccch1mneyyy.dshgo x86_64 "$out/native-build-product.json"
manifest="$(cat "$RUNNER_TEMP/2046-xctestrun-path.txt")"
python3 - "$products" "$out" <<'PY'
from pathlib import Path
import json,sys
products,out=map(Path,sys.argv[1:]);r=json.loads((out/"native-build-product.json").read_text())
assert r["appArch"]==r["testBundleArch"]=="x86_64"
assert not (products/r["appRelative"]/"dsh-runtime/runtime.zip").exists(),"Unexpected embedded engine archive"
(out/"app-arch.txt").write_text(r["appArch"]+"\n")
PY
python3 - "$out" <<'PY'
from pathlib import Path
import json,sys
out=Path(sys.argv[1]); read=lambda n:(out/n).read_text().strip()
f=json.loads((out/"flutter-machine.json").read_text());boot=json.loads((out/"boot-receipt.json").read_text())
assert read("host-arch.txt")==read("app-arch.txt")=="x86_64"
assert read("xcode.txt")=="Xcode 26.6\nBuild version 17F113" and read("sdk-version.txt")=="26.5"
assert f["frameworkVersion"]=="3.47.7" and f["frameworkRevision"]=="abaf9c523780a608bd46686fd5e53740a07077f8" and f["dartSdkVersion"]=="3.13.5"
assert boot["booted"] and boot["runtimeBuild"]=="23F77" and boot["runtimeVersion"]=="26.5"
identity={"hostArch":read("host-arch.txt"),"appArch":read("app-arch.txt"),"macos":read("macos.txt"),"xcode":read("xcode.txt"),"sdk":read("sdk-version.txt"),"runtime":boot["runtime"],"runtimeBuild":boot["runtimeBuild"],"runtimeVersion":boot["runtimeVersion"],"model":boot["model"],"deviceType":boot["deviceType"],"flutter":f["frameworkVersion"],"frameworkRevision":f["frameworkRevision"],"dart":f["dartSdkVersion"],"xcodeproj":read("xcodeproj-version.txt")}
(out/"platform-identity.json").write_text(json.dumps(identity,sort_keys=True,indent=2)+"\n")
PY

# Xcode's generated xctestrun describes its test products, including the UI
# target app; test-without-building installs/launches those products. Check
# the profile is still absent. No explicit simctl install/launch or fallback.
bash "$fixture/fresh-profile.sh" "$out" fresh-profile-test
set +e
run --name test-without-building --cap 360 --reserve 60 --stdout "$out/native.log" -- xcrun xcodebuild test-without-building \
  -xctestrun "$manifest" -destination "id=$sim" -only-testing:Gesture2046UITests \
  -parallel-testing-enabled NO -maximum-concurrent-test-simulator-destinations 1 \
  -resultBundlePath "$out/native.xcresult"
status=$?
set -e
printf '%s\n' "$status" > "$out/xcode-status.txt"
# Other exits/timeouts are platform infrastructure failures, not baseline-red.
if [[ "$status" != 0 && "$status" != 65 ]]; then
  echo "INCONCLUSIVE test-without-building exit $status" >&2; exit 1
fi
run --name app-container-after-test --cap 30 --stdout "$RUNNER_TEMP/2046-app-container.txt" --stderr "$out/app-container-after-test.log" -- \
  xcrun simctl get_app_container "$sim" io.github.ccch1mneyyy.dshgo data
container="$(cat "$RUNNER_TEMP/2046-app-container.txt")"
cp "$container/tmp/dsh-2046-native-pointer.jsonl" "$out/pointers.jsonl"
run --name xcresult-tests --cap 45 --stdout "$out/tests.json" --stderr "$out/xcresult-tests.log" -- \
  xcrun xcresulttool get test-results tests --path "$out/native.xcresult"
run --name xcresult-attachments --cap 45 -- xcrun xcresulttool export attachments --path "$out/native.xcresult" --output-path "$out/attachments"
run --name native-verdict --cap 30 --stdout "$out/verdict.json" --stderr "$out/native-verdict.log" -- \
  python3 "$fixture/check-results.py" --subject "$kind" --tests "$out/tests.json" --attachments "$out/attachments" \
  --pointers "$out/pointers.jsonl" --xcode-status "$status"
git diff --name-only HEAD -- lib pubspec.yaml pubspec.lock | tee "$out/production-changes.txt"
test ! -s "$out/production-changes.txt"
python3 "$fixture/check-stage-receipts.py" "$out/stage-receipts.jsonl" "$kind" "$out/stage-verdict.json"
