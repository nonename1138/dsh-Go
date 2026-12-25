#!/usr/bin/env bash
# Pinned official Intel SDK, same verified archive as v2.
set -euo pipefail
test "$(uname -m)" = x86_64
test -d "$DEVELOPER_DIR"
archive="flutter_macos_${FLUTTER_VERSION}-stable.zip"
curl --fail --location --retry 1 --connect-timeout 20 --max-time 300 --output "$RUNNER_TEMP/$archive" "https://storage.googleapis.com/flutter_infra_release/releases/stable/macos/$archive"
printf '%s  %s\n' "$FLUTTER_SHA256" "$RUNNER_TEMP/$archive" | shasum -a 256 -c -
unzip -q "$RUNNER_TEMP/$archive" -x 'flutter/bin/cache/artifacts/engine/android-*/*' -d "$RUNNER_TEMP"
rm -f "$RUNNER_TEMP/$archive"
echo "$RUNNER_TEMP/flutter/bin" >> "$GITHUB_PATH"
ruby -rxcodeproj -e 'puts Xcodeproj::VERSION; abort "Expected the audited Xcodeproj 1.28.1" unless Xcodeproj::VERSION == "1.28.1"'
