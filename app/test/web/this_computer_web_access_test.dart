// This tests routing/diagnostics, not the presence of a native Windows WebView.
import 'dart:async';

import 'package:dsh_app/l10n/l10n.dart';
import 'package:dsh_app/remote/link_status.dart';
import 'package:dsh_app/state/connection_state.dart';
import 'package:dsh_app/state/hosts_state.dart';
import 'package:dsh_app/ui/web/dsh_web_launcher.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class _Active extends ActiveHostController {
  _Active(this.selected);
  final HostRef selected;
  @override
  HostRef build() => selected;
}

class _Link implements HostLink {
  _Link(this.status);
  @override
  HostLinkStatus status;
  final events = StreamController<HostLinkStatus>.broadcast();
  @override
  Stream<HostLinkStatus> get statuses => events.stream;

  void set(HostLinkStatus next) {
    status = next;
    events.add(next);
  }

  // The diagnostic must not dial, discover credentials or start an engine.
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  test('this computer: connected before first tap, true disconnect, and reconnect', () async {
    const connected = HostLinkStatus(HostLinkPhase.connected);
    final link = _Link(connected);
    final container = ProviderContainer(
      overrides: [
        activeHostProvider.overrideWith(() => _Active(HostRef.thisComputer)),
        hostNameProvider.overrideWith((ref, host) => 'mine'),
        hostLinkProvider.overrideWith((ref, host) => link),
      ],
    );
    addTearDown(() async {
      container.dispose();
      await link.events.close();
    });
    final access = container.listen(dshWebAccessProvider, (_, _) {});
    String reason() => (access.read() as NoDshWeb).reason;
    expect(reason(), appL10n.webHostUnavailable);
    await container.read(hostLinkStatusProvider(HostRef.thisComputer).future);
    link.set(HostLinkStatus.idle);
    await Future<void>.delayed(Duration.zero);
    expect(reason(), appL10n.webConnectHostFirst('mine'));
    link.set(connected);
    await Future<void>.delayed(Duration.zero);
    expect(reason(), appL10n.webHostUnavailable);
  });

  test('a paired computer keeps its existing Web route and never reads the local link', () {
    final container = ProviderContainer(
      overrides: [
        activeHostProvider.overrideWith(() => _Active(const HostRef.computer('paired'))),
        hostNameProvider.overrideWith((ref, host) => 'paired'),
        hostLinkProvider.overrideWith((ref, host) => throw StateError('unexpected link read')),
      ],
    );
    addTearDown(container.dispose);
    final access = container.read(dshWebAccessProvider);
    expect((access as NoDshWeb).reason, appL10n.webConnectHostFirst('paired'));
  });
}
