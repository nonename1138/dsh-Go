// Native DSH counts do not describe an external Agent's session list.
import 'package:dsh_app/state/agent_backend_state.dart';
import 'package:dsh_app/state/workspaces_state.dart';
import 'package:dsh_app/ui/common/list_page_row.dart';
import 'package:dsh_app/ui/workspace/workspace_switcher.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../shell/golden_harness.dart';
import 'support.dart';

class _Backend extends Notifier<String?> {
  @override
  String? build() => null;
  void choose(String? value) => state = value;
}

final _backend = NotifierProvider<_Backend, String?>(_Backend.new);

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('workspace switcher hides DSH counts under an external backend and restores native counts', (
    tester,
  ) async {
    usePhoneSurface(tester);
    final host = sampleWorkspaceHost();
    final overrides = [
      ...workspaceOverrides(host, livePrefs: true),
      activeAgentBackendProvider.overrideWith((ref) => ref.watch(_backend)),
    ];
    await tester.pumpWidget(
      goldenApp(
        home: Scaffold(body: WorkspaceSwitcher(onManage: () {})),
        brightness: Brightness.light,
        overrides: overrides,
      ),
    );
    await tester.pumpAndSettle();
    final container = ProviderScope.containerOf(tester.element(find.byType(WorkspaceSwitcher)));
    await tester.tap(find.descendant(of: find.byType(WorkspaceSwitcher), matching: find.byType(InkWell)));
    await tester.pumpAndSettle();

    Map<String?, String?> counts() => {
      for (final row in tester.widgetList<ListPageRow>(
        find.descendant(of: find.byType(WorkspaceSheet), matching: find.byType(ListPageRow)),
      ))
        row.title: row.meta,
    };
    final native = counts();
    expect(native['全部对话'], '6');
    expect(native['博客'], '1');
    expect(native['dsh-app'], '4');

    for (final backend in ['codex', 'claude', 'acp:dsh']) {
      container.read(_backend.notifier).choose(backend);
      await tester.pumpAndSettle();
      expect(counts().keys, native.keys);
      expect(counts().values, everyElement(isNull));
    }
    container.read(_backend.notifier).choose(null);
    await tester.pumpAndSettle();
    expect(counts(), native);

    container.read(_backend.notifier).choose('codex');
    await tester.pumpAndSettle();
    await tester.tap(find.text('博客'));
    await tester.pumpAndSettle();
    expect(
      container.read(workspacePrefsProvider).selected,
      'ws-2',
      reason: 'the same workspace directory remains selectable for the external Agent',
    );
  });
}
