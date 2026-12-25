# Issue #3706 — supplemental Android 13 emulator evidence

This is a **sanitized evidence extract**, not a new source fix, APK, or re-release.

- Original issue: https://github.com/ccch1mneyyy/dsh-Go/issues/3706
- Actual matched hosted run: https://github.com/nonename1138/dsh-Go/actions/runs/51793764634
- Completed baseline / fixed / comparison jobs: [160120935578](https://github.com/nonename1138/dsh-Go/actions/runs/51793764634/job/160120935578), [160120935892](https://github.com/nonename1138/dsh-Go/actions/runs/51793764634/job/160120935892), [160125624952](https://github.com/nonename1138/dsh-Go/actions/runs/51793764634/job/160125624952).
- Test-only commit: https://github.com/nonename1138/dsh-Go/commit/d4593f2ad14b1772124e73ec08cca5e30a9f0725
- Baseline: https://github.com/nonename1138/dsh-Go/commit/da15c4d81b3c56b58c070838898fcb7a3df33d73
- Historical fix: https://github.com/nonename1138/dsh-Go/commit/f5919cd7c7bb47929c96c0c248acafcb941ee20d

The two subjects compiled, installed, and ran on separate matched stock AOSP Android 13 / API33 x86_64 emulators (system image revision 2). The test-only screen calls the production `DeviceAttachmentPicker` multi-image and one-image routes and the production `forumImagePickerProvider`; it does not drive every production editor screen. The app UID was verified against installed PackageManager records. Normal MAIN/LAUNCHER alias starts, resumed app state, and actual foreground system picker were observed through Android developer tools. There was no application permission change.

| Observed behavior | Baseline | Historical fix |
|---|---|---|
| Multi limit 9, single limit 1, forum picker open (3 cases each) | App-originated `GET_CONTENT` 3/3; DocumentsUI `PickActivity` visible 3/3 | App-originated `PICK_IMAGES` 3/3; MediaProvider `PhotoPickerActivity` visible 3/3 |
| Native Back cancellation and return to test display | 3/3, zero returned selections | 3/3, zero returned selections |
| Actual UI multi-image selection, two synthetic images | Not requested (legacy control) | 2 decoded images, `blue,red` |
| Actual UI one-image selection | Not requested (legacy control) | 1 decoded image, `blue` |

The synthetic selection check decodes actual returned attachment bytes and checks their center RGBA pixel; it does not compare original PNG bytes or prove arbitrary image formats. The exact app-origin action is distinguished from OS policy which may reroute `GET_CONTENT` on other Android builds. This is native stock-emulator evidence, not Redmi/OEM hardware, iOS/HarmonyOS, API36/37, or the reporter's specific device. No real user account/files/models or real chats were involved.

The baseline and fixed `result.json` and corresponding `verified-native-result.json` and actual comparison `paired-verdict.json` are byte-exact copies of the hosted structured records. Selected launcher, PackageManager, boot and installation receipts are also byte-exact. `provenance.json` summarizes independently verified hashes, exact source trees, actual toolchain and original CI artifact IDs/sizes/hashes. We reran the same committed evidence gate over the full original CI artifacts in a separate readback and reproduced the hosted paired conclusion exactly; that was not a second emulator experiment. `SHA256SUMS` verifies each extract member. The complete logs, device UI dumps, absolute runner paths, APK binaries, credentials and account information are not included. The action/result marker strings in the JSON are filtered runtime observations, not a retained complete device log.
