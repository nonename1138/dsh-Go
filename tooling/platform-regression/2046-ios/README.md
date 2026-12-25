# Issue #2046: actual iOS simulator gesture evidence (test only)

- Baseline: `da15c4d81b3c56b58c070838898fcb7a3df33d73`.
- Historical repair published at `b45f5b4aa7745f17c93fec04972c5cb647b82a4f`.
- Default branch and release APK/IPA are not changed or published. The proposed v2 trigger is only a push of the exact `test/platform-2046-ios-intel-v2-20261225` branch. Both matrix legs use standard free public-repo `macos-26-intel` runners, with read-only repo permission, no saved credentials, no secrets, no release steps, no user data.

This is intentionally different from the previous WidgetTester test: the existing no-engine iOS tour infrastructure builds an actual Runner app for an iPhone Simulator with a test-only Dart main. It mounts the same production HomeShell, ChatScreen, markdown code and table renderers, using the existing synthetic state providers. It does **not** start an embedded model engine. All Dart HTTP requests are rejected by the test-only client. No real authentication, host, account, or model is used. The native XCTest target is generated only in the disposable runner checkout after the normal simulator build; the production Xcode project is not committed.

XCUITest first drags left to scroll the actual wide inner view, releases, then presses and slowly drags right again inside that same real scroll view. An independent read-only probe records native touch packet positions, actual device slop, inner ScrollPosition, rendered drawer and quick panel visibility. A baseline is a valid RED only if both wide code and table tests specifically show a stationary inner offset and drawer activation, while the ordinary vertical+edge drawer controls pass. The fixed leg must have native input samples in the same 8..device-slop window, real inner movement, neither panel opening, and identical passing controls. An unsupported simulator, failed build, missing telemetry, unsuitable native drag sampling, failed control, or baseline that passes is **inconclusive**, not evidence of repair. Timing/offset data are synthetic test observations only. Raw native test result attachments, test logs, pointer trace and simulator/Xcode version record are retained for three days.

### v1 failure and v2 correction

Actual fixed-subject hosted run [51779857413](https://github.com/nonename1138/dsh-Go/actions/runs/51779857413) on arm64 produced artifact 17847134067 (SHA-256 `1d43067323eaf788d8d4949b5c5fe0bf3b872c13a22434cbde91e72cf3a40d6b`). Dart analysis passed, ordinary simulator Runner.app built (316.7s), but the UI target's Xcode link output collided with its directory at `-Runner.app/PlugIns/.xctest`. Exit 65, testing cancelled before any gesture assertions; the baseline was never acquired by a runner. No pointer-log evidence exists. No conclusion about #2046 can be drawn from those jobs.

Actual CI Xcodeproj was 1.28.1. Replaying both generators on Linux using that exact gem and the identical historical Runner project demonstrated that project-level PRODUCT_NAME and v1 UI target PRODUCT_NAME were absent in all three configurations. V2 explicitly sets `PRODUCT_NAME=Gesture2046UITests` and native XCTest Runner/simulator-only identity on the temporary target. The existing app/test target settings, dependencies, original scheme and Flutter prepare preaction were preserved. The temporary scheme has only Gesture2046UITests as testable. Before native execution, real Xcode's resolved settings must show the named `.xctest` wrapper and separately named executable, UI-testing product type, Runner target, correct SDK/arch and no hosted-unit-test loader. Missing/invalid settings are an infrastructure failure, not a regression result.

Because v1 arm64 yielded no native gesture observations and hit capacity limits, v2 proposes one explicit matched Intel pair: iOS 26.5 build 23F77, iPhone 17 Pro device type, Xcode 26.6 build17F113, Flutter 3.47.7 framework `abaf9c523780a608bd46686fd5e53740a07077f8`, Dart 3.13.5, official Intel archive SHA-256 `17d39b000a5d0681e3f7b61a105a36f6f31dd41ab9073f625fd466f38035f901`. Actual runtime/device, host and built app architectures, Mac/Xcode/Flutter and test-product identities must match. No Apple Silicon fallback, no embedded DSH engine, no reuse of v1 ARM outcomes. [Runner labels](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [Intel runner image](https://github.com/actions/runner-images/blob/main/images/macos/macos-26-Readme.md), [Flutter release index](https://storage.googleapis.com/flutter_infra_release/releases/releases_macos.json).

Cloud Linux cannot run Xcode/iOS Simulator. Actual Ruby project-generation and both 10-case synthetic Python gates passed locally; the unchanged gesture fixture compiled in v1, but v2 has not run. The reporter's physical ARM iOS 27.2 device is distinct. This tests the recreated synthetic HomeShell/ChatScreen UI, not any real chat, actual device, system back behavior, full engine or all gestures.

References: [Apple native coordinate drag API](https://developer.apple.com/documentation/xcuiautomation/xcuicoordinate/press%28forduration%3Athendragto%3Awithvelocity%3Athenholdforduration%3A%29), [historical owner repair](https://github.com/nonename1138/dsh-Go/commit/b45f5b4aa7745f17c93fec04972c5cb647b82a4f), [report](https://github.com/ccch1mneyyy/dsh-Go/issues/2046).

## v3: eliminate the duplicate app build, fail early and locate the bottleneck

Actual v2 Intel run 51784827201, baseline job 160092446430 (artifact
17851205784), fixed job 160092446119 (artifact 17850548605), was cancelled at
the unchanged 50-minute job cap. Both matched actual simulator Runner apps
built (411.7 / 492.1 seconds), Dart analysis clean (103.6 / 118.3 seconds),
and resolved native UI product/executable settings were valid. No native
gesture assertion or pointer JSONL was produced. The baseline actual second
Xcode log showed Swift package resolution, 139 SwiftCompile and 29 CompileC
entries and reached the Flutter phase `Script-9740EEB61CF901F6004384FC.sh`
before cancellation. It used a separate DerivedData build directory and an
enabled/default index store. The historical PBX marks that Flutter backend
build phase always out of date. The fixed artifact lacks native.log after
settings preflight; there is no evidence whether boot or installation blocked
it. Do not attribute that to the app bug. Baseline actual boot took 4m41s.
The historical official Rust owner build compiled all three pinned targets
(about 11 minutes total), and the upstream iOS workflow says concurrent
background boot/download/native build made its 3-core runner slower, not faster.

The new isolated branch is `test/platform-2046-ios-single-build-v3-20261225`.
No ARM fallback, no increase of the 50-minute cap. Start a 45-minute work
deadline before checkout, leaving time for artifact upload. Boot the exact
same iPhone 17 Pro / iOS 26.5 (23F77) / Intel simulator early and sequentially,
capped at six minutes; verify actual Booted state and app absence before
expensive work. Every external stage has its own capped duration and start /
end / exit receipts. Incomplete, timeout, process failure and cancellation
cannot be considered an expected native red.

Preserve the actual original native owner preparation (including all three
architecture slices, pinned Cargo dependencies, upstream sources, generated
opt-in config and license inventory). Instead of calling the original wrapper
that additionally compiles the app, call its same native owner script and then
the pinned Flutter SDK's `build ios --simulator --debug --config-only --no-pub`
on the same Dart fixture. Before this, a locked pub resolution and strict
`flutter analyze --no-pub --fatal-infos --fatal-warnings` are mandatory.
Flutter's exact 3.47.7 source updates generated Xcode settings and normal SPM /
CocoaPods dependency handling BEFORE returning in config-only mode. This
historical project references the generated SPM package; we verify it and
any CocoaPods fallback lock without forcing CocoaPods. Assert no app bundle
exists after config-only. Generate the same isolated native UI test target
and resolve the same product preflight with the exact Flutter SPM cache path.

Run **one** Xcode `build-for-testing` for the isolated UI scheme, fixed
destination and uniquely allocated DerivedData, reusing Flutter's normal
`build/ios/SourcePackages` cache and official CI no-index-store setting. No
plugin/signature validation skips, no permission or production source changes.
Select exactly one *generated* xctestrun, validate the actual test runner,
native test bundle and app paths/identifiers/Mach-O architectures under this
build's products; no manual manifest construction or editing. Then use
Apple's `test-without-building -xctestrun …` with the same native simulator,
and no redundant simctl install or Runner rebuild. Verify fresh profile before
test, and actual app trace plus unchanged original XCTest/checker proof after.
A build success alone or any failed/stalled installation cannot count as a red
or green gesture verdict. The old original Swift/Dart fixture and result
checker are byte-for-byte unchanged.

Pinned primary references:
- Flutter `build_ios.dart` config-only and `usesPubOption`: https://github.com/flutter/flutter/blob/abaf9c523780a608bd46686fd5e53740a07077f8/packages/flutter_tools/lib/src/commands/build_ios.dart
- Flutter `ios/mac.dart` generated settings, dependency setup before config-only return, actual CI build flags: https://github.com/flutter/flutter/blob/abaf9c523780a608bd46686fd5e53740a07077f8/packages/flutter_tools/lib/src/ios/mac.dart
- Flutter SPM cloned cache arguments and package validation: https://github.com/flutter/flutter/blob/abaf9c523780a608bd46686fd5e53740a07077f8/packages/flutter_tools/lib/src/ios/xcodeproj.dart
- Flutter strict analyze flags: https://github.com/flutter/flutter/blob/abaf9c523780a608bd46686fd5e53740a07077f8/packages/flutter_tools/lib/src/commands/analyze.dart
- Apple build-for-testing and test-without-building: https://developer.apple.com/documentation/xcode/configuring-your-xcode-cloud-workflow-s-actions and https://developer.apple.com/videos/play/wwdc2019/413/

Local unit tests for stage timeouts, exact manifest/product selectors and
receipt gating use synthetic subprocess/plist fixtures. They are NOT actual
macOS build or native gestures. The speed-up is a design eliminating a
duplicate full compile, not a benchmark or promised native pass. Only an
actual matched v3 pair with complete new receipts and original native proof
can establish viability for the other retrospective iOS cases.
