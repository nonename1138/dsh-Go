# #3706 actual Android emulator route proof (test-only, mandatory native evidence v6)
Exactly two initial API33 jobs, baseline da15c4d81b3c56b58c070838898fcb7a3df33d73 versus candidate f5919cd7c7bb47929c96c0c248acafcb941ee20d, same AOSP system image package. GitHub standard public ubuntu-24.04 x64 runners only; no paid runner, release, account, secrets, app permission changes, or external issue comments. The probe imports the actual historic app DeviceAttachmentPicker and forumImagePickerProvider and copies only an identical standalone Dart entrypoint into each temporary checkout. No production files or lock changed.

Each case freshly launches the test app. The app-originated intent is captured using Android ActivityTaskManager START and exact app UID; the visible system component and cancel callback are recorded separately. The old Android13 GET_CONTENT can legitimately be resolved by Android's policy to the visual picker; we do not claim old UI red if the visible component is the same. The expected app-originated action is GET_CONTENT on API33 baseline, PICK_IMAGES on API33 fixed; at API36+ both old and new should PICK_IMAGES. The verified baseline is expected to have `app_visual_contract_met=false`, while the verified fixed ref should have `app_visual_contract_met=true`. The baseline may still visually show PhotoPicker; this is not proof of the Redmi UI symptom. No result based on a Dart fake, canned callback, forced system selector, or forced grants.

On fixed only, two solid-color PNGs generated locally and written via normal developer fixture copying/scan requests to a fresh disposable emulator. Actual picker UI must contain exactly two recognized thumbnail nodes. The probe uses their observed bounds and actual Add button, then verifies decoded returned image colors and count (2 and 1). If native UI, media scan, action log, boot, dependencies, or selection cannot be verified, fail visibly with a blocked_or_failed receipt, not a success. API36/37 controls may be added to matrix after API33 result using the exact public stock x86_64 system packages; no claim they ran in this initial version.

This tests #3706 Android picker launch/selection only, not #4117 HarmonyOS URI handling, #4321 overlay, real OEM/Redmi, private photos, backend, or screenshot permission paths. Only tiny synthetic evidence (versions, source, action/component, counts/colors) retained, no APK or full logcat. Downloaded tools/actions use existing fixed project CI revisions, read-only checkout. No default branch or historical fix branch edits.

Official GitHub runner hardware acceleration: https://docs.github.com/en/actions/reference/runners/github-hosted-runners
Official Android visual picker contract: https://developer.android.com/reference/androidx/activity/result/contract/ActivityResultContracts.PickVisualMedia

## Authorized v2 runner setup only

The first standard runner run stopped before build/emulator. The read-only follow-up found a real root:kvm mode 0660 KVM device, existing dedicated group, CPU virtualization, and the ordinary runner account lacking membership. For one approved retest only, on the dedicated disposable runner, v2 checks that state and appends only that account to the existing KVM group when needed. It verifies unchanged inode/owner/group/mode, exactly the original groups plus only kvm if added, and runs the official acceleration check and emulator in the same refreshed **unprivileged** runner shell. No global device chmod/chown, extra groups, root emulator, app permission grants, sandbox/SELinux changes or software acceleration fallback. If the device/access/account/group state is inconsistent or denied the test stops. Both audited Dart/Python probe fixtures and the two API33 historical source/image jobs are byte-identical to v1. No main/production-source modification.

GitHub's documented standard Linux Android acceleration and need for KVM group access: https://github.blog/changelog/2024-04-02-github-actions-hardware-accelerated-android-virtualization-now-available/ . We do not use its broader example device mode change.

## v3 SDK PATH preflight (test-harness correction only)

Both v2 API33 jobs (run 51782775505) established the already-approved ordinary group access, installed the official emulator/platform-tools and selected API33 x86_64 image revision 2, but stopped on the host at `adb version` with exit 127. No APK, Android process or UI behavior ran. The SDK installed receipt included platform-tools 37.0.3 and emulator 37.3.10; the bare command depended on the Actions step PATH. This is an infrastructure defect in the test harness, not another dsh-Go product defect.

v3 keeps the two historical refs, image, runner type, normal group checks, KVM identity verification and both UI probe files unchanged. One shared SDK resolver now canonicalizes the runner's existing ANDROID_HOME (and requires any ANDROID_SDK_ROOT to agree), checks the command-line-tools pair within that root, explicitly gives sdkmanager that same root, and discovers/checks the installed adb, emulator and versioned aapt binaries and package metadata. It records the versions and available Pixel AVD profile before the costly app build. Every shell SDK invocation uses the resolved absolute executable, including the nested boot wait and cleanup. The build shell retains Flutter/Gradle action PATH while prefixing checked Android tools; the ordinary refreshed emulator shell constructs its own explicit SDK/Java + system PATH. The same receipt must match across install, build and emulator shells; the byte-identical Python probe's subprocess PATH must resolve the exact verified adb. No new host groups, permission changes, global PATH edits, action credentials, APK publication or app changes.

The synthetic resolver regression covers absent and shadowed SDK PATH, directory names with spaces, nested shell and Python subprocess resolution, latest/versioned command-line tools, an internal symlink, missing tools or package metadata, mismatched SDK roots, missing Java, and an escaping executable symlink. These tests prove path selection only, not emulator behavior. The same tests run in the CI job before installing the image. Official tools/paths: https://developer.android.com/tools/ and https://developer.android.com/tools/sdkmanager and https://developer.android.com/tools/variables . The v2 KVM group action may run again only if the owner authorizes this new run; no new run is implied by preparing v3.

## v4 official host runtime dependency preflight (test-only)

Both v3 API33 jobs passed the 13 synthetic SDK PATH regressions, normal KVM group precondition, exact API33 image install, and absolute-path real adb 37.0.3 check. Both stopped at the official SDK emulator 37.3.10 `-version` before APK build or Android boot: the actual full qemu-system-x86_64 loader reported `libpulse.so.0: cannot open shared object file`. This is a missing host runtime library, not a dsh-Go bug. `-no-audio` controls emulator behavior after loading and cannot supply a missing ELF dependency. Do not bypass the full binary, audio library dependency, or security controls.

We downloaded Google's exact stable SDK emulator archive build 16970787 (350,068,887 bytes) in cloud scratch, verified its SHA-1 against the official repository metadata, and independently inspected the 121 x86_64 host ELF files using readelf. The normal full QEMU has direct DT_NEEDED libpulse.so.0; the headless variant does not, which explains why the standard version command can fail even though the intended run is headless. Qt/WebEngine, SwiftShader EGL/GLES and the bundled Vulkan loader/ICD, plus normal emulator/AVD helper files were examined. The v4 manifest pins the hashes and sizes of 90 relevant verified official files (26 loader trace roots; only startup/graphics/headless and normal helpers, verified bundled library search directories). It intentionally excludes optional Qt XCB plugin-only ICE/SM and optional TIFF plugin libtiff.so.5 from the installation decision; no blanket desktop/imageformat/graphics package install. The manifest's official archive SHA, revision and build metadata are recorded for provenance. Real local Debian 13 read-only loader traces on all 26 selected roots resolved, but that is not an Ubuntu CI package transaction, emulator run or device test.

The disposable standard Ubuntu 24.04 runner now verifies those exact official SDK bytes before glibc loader traces. The diagnostic library search path consists solely of the verified stock SDK directories, only in the trace child; it is never exported to the actual emulator/app. Every observed missing SONAME is mapped only to a reviewed Ubuntu package family. Unknown SONAMEs, core loader/glibc issues, ABI version errors, unverified binaries or mismatched emulator version stop with evidence, not guessed packages. For the known failure, Ubuntu Noble amd64 `libpulse0` provides libpulse.so.0; its normal apt dependency closure is appropriate, not PulseAudio daemon/audio group changes.

Only if missing mapped libraries exist: prepare a temporary signed Ubuntu Noble/main+universe source list and fresh list/cache state, verify Ubuntu archive keyring and exact candidate origin/version, simulate and install exactly the pinned measured packages with ordinary apt dependencies, no recommends, no removals or package-upgrade command. No third-party package repositories, daemon/desktop installs, arbitrary scripts, root emulator, security flags or global apt config edits. Re-run the entire verified loader trace after this one transaction and require zero missing libraries. Then execute the real official SDK `emulator -version`, not a fabricated success. The same nonroot, exactly-group-refreshed runner context performs the actual `-accel-check` and identical Pixel AVD creation before the expensive Android app build. The existing actual process identity/capability/group/KVM-device verification and real emulator boot/UI probe are unchanged. Any disagreement is a blocker; no software-acceleration fallback and no newer SDK substitution. v4 preparation does not authorize another execution.

Synthetic dependency tests cover actual missing-Pulse output, no-op and deduplicated package plans, correct Noble t64 PNG package, unknown/optional/base-loader and ABI errors, exact signed Ubuntu candidate versus foreign/mixed/local/absent sources, and verified SDK manifest/hash/symlink/extra loader candidate gates (21 checks). The unchanged 13 path tests remain separate. Official Google SDK index: https://dl.google.com/android/repository/repository2-1.xml ; Android Linux build/runtime requirements (not a script to copy): https://android.googlesource.com/platform/external/qemu/+/refs/heads/emu-main-dev/android/docs/LINUX-DEV.md ; official Ubuntu Noble library files: https://packages.ubuntu.com/noble/amd64/libpulse0/filelist ; official emulator commands: https://developer.android.com/studio/run/emulator-commandline . The actual historical Android release refs retain compileSdk and NDK from the same pinned Flutter SDK; both x64 flavor and deliberate targetSdk28 remain unchanged. No mobile behavior has been verified by these host checks.

## v5 false-green harness correction (no dsh-Go production change)

The actual v4 paired run 51787161080 (base job 160099848993, fixed
160099849576) reported successful jobs, but that was **not proof of Android
picker behavior**. Both exact ZIP artifacts contain real preflight and APK SHA
receipts, 90 verified official emulator files, all 26 loader traces resolved
after the one official Ubuntu libpulse0 installation, stock API33 x86_64 image
revision 2, actual KVM acceleration, and the real `after_exec` process identity.
Both stop there: there is no `after_boot`, no APK installation receipt, no
`result.json`, no cancel or selection evidence. The real boot job logs after
the initial KVM check contain only the ADB server's normal startup messages
then the upload step. The exact source version of the missing final behavior
is unchanged from v1.

The old workflow sent the commands for a long refreshed same-user Bash
session on its standard input (`bash -s < <script>` effectively). The official
ADB shell client can forward that same standard input to a remote shell
command even when used for a simple property query. A benign local stdin
draining child reproduced the structural error: apparent exit 0 with the
post-child completion command never executed. This matches the observed
after-exec-only v4 evidence, although the v4 logs do not individually trace
which ADB call consumed the remaining script. A status code cannot establish
native success. Official AOSP implementation:
https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/client/commandline.cpp .
The normal `adb shell -n` option prevents reading standard input.

v5 moves **all** three refreshed same-user scopes to checked-in script files
executed with standard input explicitly closed. Each scope also closes its
own stdin, the ADB shell property/UI calls use `-n`, and the Python probe uses
subprocess stdin DEVNULL. The prebuild check must reach its completion marker;
the boot path records actual ordered phases from emulator exec and ADB
connection, through verified API/ABI/fingerprint/boot property and actual
process identity, successful APK installation, native probe launch and
completion. Cleanup preserves the original exit status. The published Dart
fixture is byte-identical. Python UI actions and color decoding are unchanged;
the added receipt fields record the installed package/activity/UID, matched
app-originating ActivityTaskManager START action and its exact observed UID,
fresh probe start marker, and parsed synthetic callback marker. No actual
model, accounts, access grants, new native app behavior, KVM/device mode
changes, package permission expansion, root emulator, or production files.

A separate parent workflow step **must** parse and validate actual
`result.json`, both real process checks, six ordered phases, actual APK
install success, expected historical tree/fixture and stock Android boot
receipts. It requires exactly three actual multi/one/forum launches with
expected old GET_CONTENT vs fixed PICK_IMAGES, observed stock picker
foreground, canceled callback count 0, and on fixed exactly 2 returned
synthetic red/blue images and 1 returned red or blue image. Base selection
was deliberately not tested. The paired artifact job independently rechecks
both full receipts and compares exact platform fingerprint, image, fixture
hashes and matching toolchain. No native result, missing marker, malformed or
wrong result, subprocess premature EOF even with exit 0, wrong UID/action,
or incomplete selection fails; these conditions cannot be turned green by
stdout or the child exit code. The 31 synthetic contract tests (including
the actual generic EOF counterexample and file-backed success control) are
new gate tests, not Android behavior evidence. Both actual v4 artifact ZIPs
were independently rejected by the new gate; even adding only the new
prebuild marker to disposable negative copies leaves their actual
after-exec-only process receipts insufficient. The unchanged 13 path and
21 host dependency regression checks are separate.

The original two API33 historical source refs, official emulator archive,
image/toolchain, apt transaction scope, same unprivileged account and
dedicated group and KVM mode/identity/capability launch checks are unchanged.
Only a newly authorized paired v5 run that meets every required native
predicate can produce new behavior evidence. It is still stock Android
API33 emulation, not the reporter's Redmi ROM nor real hardware, and a
baseline visually rerouted by Android into PhotoPicker remains distinct from
the app-originating GET_CONTENT action. Do not infer API36/37 controls.

## v6 actual packaged/installed launcher correction (test-only)

The v5 run 51790131821, exact harness commit 723d412a64bd0a8c860895e29d170e0e0e2eb9fe,
built both historical APKs and **actually booted** both stock API33 x86_64
emulators (same image revision 2 and build fingerprint), verified the normal
unprivileged QEMU process before/after boot, and reached boot_verified. Both
44-member artifacts stop there: no installed APK receipt, probe, picker
intent, or selection. Native job status failed immediately after that phase.
The v5 parser assumed that aapt dump badging includes a launchable-activity
line. Both exact historical source manifests instead declare an exported
.MainActivity **without** a launcher filter, and a single enabled exported
.LauncherMist activity-alias with MAIN/LAUNCHER targeting that activity;
the four alternate icon aliases start disabled. The identical relevant
source manifest SHA-256 is
a47cc95452bc5dc085c3bf3243fc5242857e808e667c0555d890c96d9ec99677.
The identical Gradle file SHA-256 is
227b09a0a5fc7395b9c5f8143ee75df732e8e0eb95b4052e3af2f0ed2911cfa4;
the expected normal x64 APK package is io.github.ccch1mneyyy.dsh_app.

Using the same official Android Build Tools 37.0.0 AAPT/AAPT2 release, the
resource-only direct activity control prints the expected badging launcher,
but a resource-only APK using the historical enabled alias/disabled alternate
layout produces a package line and **no** launchable-activity line, with
the official tool reporting success. The old parser consequently exits 1
with no output. We do not have the v5 APK bytes, so the diagnosis is based
on its observed phase boundary, original APK parser/source manifests, and
this reproduced official-tool counterexample, not direct inspection of the
discarded CI APK.

v6 validates the actual compiled APK via the official sibling
aapt2 dump xmltree --file AndroidManifest.xml, using the same checked SDK
root and AAPT2 2.20-15087165 (the exact tool prints its version on stderr,
so all three stage receipts merge stdout/stderr). The independent gate requires the exact normal
application ID, one enabled bare MAIN/LAUNCHER entry (not two separate
intent filters), the expected exported .LauncherMist alias and enabled
exported .MainActivity target. Unknown or contradictory data fails closed.
Build-time proof occurs before emulator boot; the refreshed emulator scope
verifies the built APK bytes and rechecks identical XML and manifest identity
before ordinary installation. No alternative activity or synthetic default
can replace the actual packaged launcher.

After ordinary APK installation without permission grants, the real installed
PackageManager must resolve MAIN/LAUNCHER with package restriction and
user 0 to that exact alias, and must report the exact installed app UID.
The probe launches that alias via real am start -W -a MAIN -c LAUNCHER -n
(after a normal force-stop), never calling MainActivity directly, changing a
component's enabled state, or modifying profiler/permission/OS policy. Each
normal launch records its real Starting intent, successful status, started
Activity (alias or its target as Android reports it), and observed resumed
alias/target with the actual uniquely visible app probe button. The same
UID must own the picker START and actual original callback markers.
Mandatory independent evidence checks re-read and compare the packaged XML
across stages, installed resolver/UID, real launcher/foreground receipts and
all original native route/cancel/selection reports; incomplete runs cannot
turn green.

The 18 checks (13 official AAPT/AAPT2 resource-only fixture methods, one
real AAPT2 version-stream check, four synthetic PM/launch receipt methods) include normal
direct and alias layout, wrong/disabled/ambiguous components, target,
application identity, separate filters/data constraints, definitively
unrelated resource-valued attributes versus unresolved possible launchers, and wrong/stale
installed or launched activity/UID. These are parser/receipt tests, not
device behavior. The 40 synthetic mandatory-evidence contract tests retain
all 31 prior v5 checks and add launcher evidence negatives. Both historical
refs, Dart picker fixture (unchanged SHA), toolchain/KVM/nonroot group policy,
system image, permitted apt transaction, and actual picker semantics are
unchanged. No release/main or production source changes. A fresh separately
authorized v6 paired run is required for actual Android picker proof;
v5 established platform boot only. The original OEM device and API36/37
remain outside this coverage.
