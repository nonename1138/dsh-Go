#!/usr/bin/env bash
# One exact source subject, a fresh hosted iPhone simulator, synthetic Messages only.
# Reuses the official repository's iOS engine and app build path. No release/signing.
set -euo pipefail
subject="$(cd "$1" && pwd)"; expected="$2"; fixture="$(cd "$3" && pwd)"; out="$4"; kind="$5"
mkdir -p "$out"; out="$(cd "$out" && pwd)"
case "$kind" in
  baseline) tree=fb26a2c8db9cd1fffea0dbaae6af1f484a1f27a9; adapter=34b8bffe56aea489b9c0d0d315b1bcea5dd4bcaeb493fa6c08c67949b45c1b39 ;;
  fixed) tree=d7946609ad3c8a9c679c898adb06f71ff8530c38; adapter=1a88cb0ec093262f9eb0590c2ace6185132f4a0050b37b4dbe5d501f5373017b ;;
  *) exit 1 ;;
esac
cd "$subject"
test "$(git rev-parse HEAD)" = "$expected"
test "$(git rev-parse HEAD^{tree})" = "$tree"
git status --porcelain --untracked-files=all > "$out/source-status-before.txt"
test ! -s "$out/source-status-before.txt"
printf '%s\n' "$expected" > "$out/source-commit.txt"
printf '%s\n' "$tree" > "$out/source-tree.txt"
files=(
  app/integration_test/ios_engine_check.dart
  app/integration_test/ios_messages_progress_fixture.dart
  app/integration_test/messages_progress_linux_contract.dart
  tooling/ios/engine-smoke/app-check.mjs
  tooling/ios/engine-smoke/messages-progress.mjs
  tooling/ios/engine-smoke/messages-progress.test.mjs
  tooling/ios/engine-smoke/messages-progress.md
)
for file in "${files[@]}"; do cp "$fixture/$file" "$file"; done
git add "${files[@]}"
printf '%s\n' "${files[@]}" | LC_ALL=C sort > "$out/expected-test-paths.txt"
check_delta() {
  git diff --name-only "$expected" | LC_ALL=C sort > "$out/current-test-paths.txt"
  cmp "$out/expected-test-paths.txt" "$out/current-test-paths.txt"
}
check_delta
shasum -a 256 "${files[@]}" > "$out/fixture-sha256.txt"
# Official preparation uses pinned NodeMobile, locked npm inputs, exact overlays.
export DSH_IOS_ENGINE_WORK="$RUNNER_TEMP/4399-engine-work"
bash tooling/ios/prepare-engine.sh 2>&1 | tee "$out/prepare-engine.log"
test -f app/ios/Engine/.ready
node="$DSH_IOS_ENGINE_WORK/node-v24.22.1-darwin-arm64/bin/node"
test -x "$node"
"$node" --version > "$out/host-node.txt"
# Reject wrong/ambiguous bytes before an expensive app build. No post-build rewriting.
python3 - "$adapter" "$out" <<'PY'
import hashlib,json,sys,zipfile
from pathlib import Path
expected,out=sys.argv[1:]; archive=Path('app/ios/Engine/runtime.zip'); out=Path(out)
member='files/node_modules/@deepseek-ai/dsh-llm-deepseek/lib/index.js'
with zipfile.ZipFile(archive) as z:
    assert z.namelist().count(member)==1,'ambiguous adapter member'
    actual=hashlib.sha256(z.read(member)).hexdigest()
assert actual==expected,(actual,expected)
with archive.open('rb') as f: archive_sha=hashlib.file_digest(f,'sha256').hexdigest()
(out/'prepared-runtime.json').write_text(json.dumps({'archiveSha':archive_sha,'adapterSha':actual},indent=2)+'\n')
PY
# Existing CI's embedded guest dependency path, only for iphonesimulator.
# It is bundled by the normal embed build phase; this regression runs no guest tool.
brew install llvm lld
python3 -m venv "$RUNNER_TEMP/4399-ish-tools"
"$RUNNER_TEMP/4399-ish-tools/bin/pip" install meson==1.7.2 ninja==1.11.1.4
export PATH="$RUNNER_TEMP/4399-ish-tools/bin:$(brew --prefix llvm)/bin:$(brew --prefix lld)/bin:$PATH"
ld.lld --version | tee "$out/lld.txt"
bash tooling/ios/build-guest-addon.sh iphonesimulator app/ios/Engine/build/iphonesimulator/guest 2>&1 | tee "$out/guest-build.log"
for name in DshGuest DshGuestBridge; do
  binary="app/ios/Engine/build/iphonesimulator/guest/$name.framework/$name"
  xcrun lipo "$binary" -verify_arch arm64
  xcrun vtool -show-build "$binary" >> "$out/guest-platform.txt"
done
# The source's normal Flutter/app pipeline. No native loader or production edits.
sw_vers > "$out/macos.txt"
xcodebuild -version > "$out/xcode.txt"
flutter --version > "$out/flutter.txt"
python3 app/tool/l10n_merge.py --no-gen
(
  cd app
  flutter pub get --enforce-lockfile
  flutter gen-l10n
  flutter analyze --no-fatal-infos --no-fatal-warnings integration_test/ios_messages_progress_fixture.dart
  flutter analyze --no-fatal-infos --no-fatal-warnings integration_test/ios_engine_check.dart
  export FLUTTER_XCODE_ARCHS=arm64
  bash ../tooling/ios/build.sh --simulator --debug -t integration_test/ios_engine_check.dart
) 2>&1 | tee "$out/app-build.log"
check_delta
# The app's bundled archive must be the actual independently checked archive.
python3 - "$out" <<'PY'
import hashlib,json,sys
from pathlib import Path
out=Path(sys.argv[1]); prepared=json.loads((out/'prepared-runtime.json').read_text())
with Path('app/build/ios/iphonesimulator/Runner.app/dsh-runtime/runtime.zip').open('rb') as f:
    bundled=hashlib.file_digest(f,'sha256').hexdigest()
assert bundled==prepared['archiveSha'],'built app archive differs from prepared runtime'
PY
sim="$(python3 tooling/ios/engine-smoke/pick-simulator.py)"
xcrun simctl list runtimes -j > "$out/simulator-runtimes.json"
xcrun simctl list devices available -j > "$out/simulators.json"
printf '%s\n' "$sim" > "$out/simulator-id.txt"
xcrun simctl bootstatus "$sim" -b
# Existing app-check verifies a fresh disposable app container, actual installed
# adapter hash, `ios-embedded/running`, five specific SDK sessions, and stopped engine.
# Whitelist environment for test process (no model/account tokens or secrets).
set +e
env -i PATH="$PATH" HOME="$HOME" TMPDIR="$RUNNER_TEMP" DEVELOPER_DIR="$DEVELOPER_DIR" LANG=C \
  "$node" tooling/ios/engine-smoke/app-check.mjs --simulator "$sim" \
  --app app/build/ios/iphonesimulator/Runner.app --mode messages-progress \
  --messages-expect "$kind" --messages-receipt "$out/messages-receipt.json" 2>&1 \
  | sed -E 's/([?&]token=)[^[:space:]&]+/\1<redacted>/g; s/([Aa]uthorization[^[:alnum:]]+[Bb]earer[[:space:]]+)[^[:space:]]+/\1<redacted>/g' \
  | tee "$out/app-check.log"
status=${PIPESTATUS[0]}
set -e
printf '%s\n' "$status" > "$out/app-check-status.txt"
test "$status" = 0
test -s "$out/messages-receipt.json"
check_delta
shasum -a 256 -c "$out/fixture-sha256.txt" > "$out/fixture-check-after.txt"
