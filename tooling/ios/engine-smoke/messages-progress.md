# Issue 4399: opt-in iOS simulator Messages regression

Test-only overlay for official historical source 9a2c6fe1f1323c2e1cf013cd44e453a0ef8190f2 (baseline) and public fix 8f0355961bdecc7c1d79d77719fc5acdceb8cf0b. This is not a new fix, release, or evidence of a physical iPhone test. Use an isolated disposable simulator on a cloud Mac. Overlay only the seven fixture files listed in messages-progress.mjs on each exact historical tree; retain the original runtime patch files. Test/fixture file SHA-256 values must match between runs.

Use the repository's pinned iOS toolchain and engine preparation/build, building app/integration_test/ios_engine_check.dart as the target as the repository already does. Do not reuse a prepared engine across refs. From the repository root, after booting a fresh simulator and building the target:

    node tooling/ios/engine-smoke/app-check.mjs --simulator "$UDID" --app app/build/ios/iphonesimulator/Runner.app --mode messages-progress --messages-expect baseline --messages-receipt "$RUNNER_TEMP/messages-baseline.json"

On the distinct exact fixed tree, freshly prepared and built:

    node tooling/ios/engine-smoke/app-check.mjs --simulator "$UDID" --app app/build/ios/iphonesimulator/Runner.app --mode messages-progress --messages-expect fixed --messages-receipt "$RUNNER_TEMP/messages-fixed.json"

No existing app profile is touched: the driver refuses a simulator with a pre-existing app container; the installed test app only uses its synthetic loopback profile and credentials and is uninstalled after the check. The production runtime configuration and defaults remain unchanged. The engine must really install and start as ios-embedded; the Messages adapter must hash exactly as its verified historical counterpart both inside the archive and installed in the app container.

The same DshClient used by the app selects the built-in deepseek-official route (NOT a pi-ai custom Anthropic provider), enters three independent 200 OK streams with only pings, comments or future events, and reads the actual session turn outcome. The fixture keeps each stream alive for 7 seconds then sends a finite late answer so baseline jobs end; the expected baseline observation is the late answer. Fixed builds must hit the configured test-only 2-second TIMEOUT with no late answer, successful finish, retry or tool call, with independent peer observation. Valid text increments every ~800 ms over 3.2s must complete on both revisions. The cancellation control uses session/cancel after a real partial text delta and expects aborted/user, no complete response. This is the shared DeepSeek Messages adapter through the API-key mount with an inert test key, NOT DeepSeek Account auth, actual model traffic, or a complete Auto review approval test.

The messages-receipt JSON contains source refs, test-file hashes, runtime.zip and adapter checksums, simulator/runtime and architecture, sanitized step/request facts, and explicit pass/fail. Publish complete receipts as test artifacts; do not interpret a missing receipt, build failure or setup failure as a regression result. Local tests on Linux check the protocol peer and gate, and can exercise the same real locked adapter over loopback:

    DSH_4399_BASE_ADAPTER=/path/to/old/node_modules/@deepseek-ai/dsh-llm-deepseek/lib/index.js DSH_4399_FIXED_ADAPTER=/path/to/fix/node_modules/@deepseek-ai/dsh-llm-deepseek/lib/index.js node --test tooling/ios/engine-smoke/messages-progress.test.mjs

The optional Linux SDK contract Dart entry is for an isolated localhost rc.2 web host plus the same synthetic peer; it does not provide iOS evidence. Do not run these fixtures against a real account or existing profile.
