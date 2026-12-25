# #4223 actual Android SQLite branch-tree projection check (preparatory test-only)

This separate isolated test workflow checks the previously published partial
optimization on actual stock Android x86_64 emulator (API33 image revision 2).
It does not implement a new fix, change snapshot retention, delete real
history, test a reporter's phone, or measure UI rendering. Historical source:
base `9a2c6fe1f1323c2e1cf013cd44e453a0ef8190f2` (tree
`fb26a2c8db9cd1fffea0dbaae6af1f484a1f27a9`) and published repair
`b6d1f1f4619365aa516d79fd5da1c72187f95c43` (tree
`2b532f8b8d9b00ad3ea9042235ce38ad067db89e`). Original public report and
partial fix: https://github.com/ccch1mneyyy/dsh-Go/issues/4223#issuecomment-8063679038 .
Exact public reproduction code is included as reference
(`public-reference-repro.dart`, SHA256
`b4b7371c0b7a824cfe39058a770765278131bffddb51d5a00ea6c8cdf4cb3524`);
exact T24Harness source is included as reference and compared with each
historical checkout (SHA256
`bdb305122c60fd0f7066fbca4ae9e8671f1496d19b6e7ce36e6bc3c4a2ba5c36`).

## Why this is distinct from Linux reproduction
The actual Flutter APK with a test-only alternate entrypoint executes the
historical `TavernEngine` and `Tavern.tree()` on Android's app process, using
the locked `sqlite3` Dart 3.9.1 native code asset. The APK x86_64 SQLite ELF
and Flutter ELF are verified, actual Android/Dart ABI checked, SQL native
SQLite version/source ID/compile options/JSON1 queried, and `dladdr` on the
actual package's loaded FFI SQLite symbol verifies the library belongs to
this installed app's package-specific APK directory, without exporting its private filesystem path.
No system SQLite substitution or host-only benchmark can count as Android
success. The actual APK SQLite native ELF bytes must match between legs
(the locked package expected download digest is
ff28e78c5b790b3eafc15ceface32c3f5626ef80f622a726c60b0b802825699a;
APK ELF may be stripped by packaging, so its observed digest is recorded
and compared, rather than asserting raw archive digest equality).
Before launch, the exact historical Gradle and AndroidManifest source hashes are verified, including the default exported LauncherMist alias targeting MainActivity; AAPT2's exact SDK version writes to stderr, so both version receipts capture both streams. AAPT2 validates the actual compiled APK XML using the same independently audited alias parser as #3706 v6. Android's installed PackageManager must resolve the normal MAIN/LAUNCHER alias for that exact package and app UID; a real normal launcher start must report the alias or its legitimate target. No deprecated launcher badging. Both install/uninstall outcomes and PID-specific marker-only logs are saved for independent parent revalidation. A real synthetic app PID-specific log marker provides machine-readable
result, independent parent gate verifies it, and no missing marker/return
code/status-only success is permitted.

The original fixture remains 12 synthetic turns, 25 nodes, 462000-byte
fictional character description; the model's events and clock are synthetic,
no real account, messages, API or existing backup. Actual request inspections
and request bodies have 12 distinct hashes; all history snapshots round-trip.
Every `tree()` sample (2 warmups, 7 measured) must compare all 12 literal
fields to reference full-row reading and match the same exact per-run SHA.
Five physical row fields (id, parent_id, extra, original, reported_usage)
plus path usage are compared unchanged before/after and hashed. Raw generated
UUID values legitimately differ between independent engine runs; only across
the two datasets normalize node and speaker identity relations for a separate
logical-tree SHA comparison. No raw cross-run identity/hash equality is
invented. Actual node extra bytes, DB size/page count (unchanged by reads)
and use statistics remain recorded. The synthetic temp root and test APK are
cleaned up; no existing app/profile, cache or history is touched.

## Controlled timing and runner
One free standard ubuntu-24.04 job checks out both exact subjects, builds
the identical debug entrypoint from both (same locked Flutter and libraries),
then boots **one** stock emulator configured 4 GiB RAM via Android's official
developer flag. Execute baseline then candidate as freshly installed
synthetic APKs on this same emulator and host, removing only the known
test-only APK between them. This avoids separate AWS/Azure runner CPU
differences; execution order, JIT, cache, thermal and virtualization still
affect timings. Seven actual sample times per leg and median/ratio are
recorded without a speed threshold or release/real-device guarantee. Correctness
is required even if speedup does not appear. No APK is uploaded or released.
Official emulator flag: https://developer.android.com/studio/run/emulator-commandline ;
Flutter debug mode emulator limitations: https://docs.flutter.dev/testing/build-modes .

The exact independently audited #3706 v5 ordinary KVM group, SDK path and
signed measured Ubuntu package plan/helpers are reused as-is. All scoped
scripts are file-backed and stdin sealed. No new permissions, root emulator,
unsafe flags, additional groups, source edits, deployment, secrets, or
third-party repository installation. The positive parent gate explicitly
requires actual boot/process and both real native app results; a green job
without evidence is not accepted. Neutral isolated owner branch only:
`test/platform-4223-android-sqlite-v2`. Preparation only until independent audit/root approval. #3706 v5 proved actual stock emulator boot without proving APK install or picker behavior; no dispatch or Android benchmark is claimed here.


## R3: correction of the actual test-entrypoint compile failure

The actual R2 run [51793941569](https://github.com/nonename1138/dsh-Go/actions/runs/51793941569),
job 160121493438, passed SDK, AAPT2, dependencies and real KVM prebuild
checks. Its baseline APK build then failed on the three calls to
`debugPrintSynchronously` in the synthetic entrypoint; there was no APK,
emulator boot, benchmark, or candidate build. In pinned Flutter 3.47.7
framework revision `abaf9c523780a608bd46686fd5e53740a07077f8`, this function
is exported by `package:flutter/foundation.dart`, but not by the public
material/widgets barrel imports used in the R2 fixture. R3 explicitly
imports that one symbol; strict analysis also prompted equivalent braces around the existing multiline mounted check. The three synchronous log calls, marker/result
contract, workload, benchmark, historical refs, platform checks and all
permissions/production sources are unchanged. The separate test-only
branch is now `test/platform-4223-android-sqlite-v2`. No actual Android
performance, storage or behavior finding can be inferred from R2's failure.
