# #3653 native iOS short-draft keyboard/focus proof
This is an **isolated test-only workflow**, not a production code change or new
fix. Historical source subjects are:
- original: `da15c4d81b3c56b58c070838898fcb7a3df33d73`, tree `e3147fbf259c3d398ad486ff0bf521f64e7ab213`;
- repair: `7972a96826e2d2d4db1888d82c31f78b40a713a6`, tree `2d93ea2d10d289cd328c468eec5a61e6fd5789e0`.

Original public report: https://github.com/ccch1mneyyy/dsh-Go/issues/3653 (Android 16 realme,
child/continuable agent chat composer remains narrow after focus). The historical
repair separates `opensOnFocus` policy from presence of the parent model footer.
Both historical projects already used long-draft wrapping behavior; avoid a long
draft here because it can independently open the baseline and conceal the defect.

## Distinct new evidence, if the paired run passes
Both legs build the actual historical Flutter app's **ChatScreen/Composer** with
an alternate test-only main, using the existing synthetic ChatHarness and a
continuable child vs ordinary parent selection; no DSH engine, account,
credentials, actual host or real messages. Unexpected HTTP operations are
rejected and recorded. Real user input comes from **XCUITest native touch on the
rendered editor and a tappable actual UIKit alphabetic SOFTWARE keyboard key**.
No Flutter WidgetTester, injected controller text, FakeViewPadding, manual
MediaQuery overrides or hardware keyboard typing are used. The app observes its
real FlutterView inset, focus, field width, plus-key vertical bounds, footer
presence, unchanged short draft and no send. Independent raw JSONL and XCTest
attachments must agree.

A deliberately labelled **fixture-only release-focus button** invokes
`primaryFocus.unfocus()` after the actual native touch. A second genuine
system-keyboard transition must be observed: UIKit keyboard gone and real
FlutterView bottom inset back to zero, short draft intact and collapsed geometry.
This tests actual OS keyboard/focus lifecycle and collapse under a controlled
focus stimulus, **not** a production keyboard dismissal affordance. This is not
a reproduction of the original Android OEM device or a claim about Android/iOS/
HarmonyOS hardware, CJK input method, a live team/host, tablet, or a long draft.

Exact child red: actual iOS keyboard, a single real key, focus, no model footer,
field width unchanged within 3 logical px, plus on same row, no height increase
within 3 logical px. Green requires field wider by >20 logical px, actual text
above plus row and composer height increase >15 logical px. Ordinary parent
must pass on both; both modes must preserve the short draft and collapse after
the fixture release. A failed build, missing real keyboard, nonmatching raw
trace, unrelated XCTest failure, or runner cancellation is inconclusive.

## Paired workflow
Push trigger is restricted to the owner fork and neutral branch
`test/platform-3653-ios-keyboard-20261225`; no default branch edits,
release/signing/deploy/secret/model, paid runners, or production files changed.
Both legs use `macos-26-intel`, Xcode 26.6/17F113, actual iPhone 17 Pro simulator
iOS 26.5 with x86_64; real runtime build, actual host/app arch, host macOS build,
Flutter3.47.7 x64 SHA-256, framework revision/Dart and Xcodeproj 1.28.1 must
match. The normal historical no-engine simulator build is used first. Explicit
UI-test product/module/executable/settings preflight from audited #2046 v2
guards the previous empty-XCTest-bundle build issue; it is not a platform pass.
XCTest is added only to a disposable checked-out build project. Both exact
historical refs and the identical test-only fixture hash are gated. Both artifact
verdicts must pass the paired comparison.

Local `test-check-results.py` (14) and `test-verify-build-settings.py` (10)
test **synthetic evidence checkers**, not native UI. Real macOS/native XCTest
execution has not yet occurred at preparation time.
