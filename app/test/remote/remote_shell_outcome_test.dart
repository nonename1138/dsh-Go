import 'package:dsh_app/remote/link_status.dart';
import 'package:dsh_app/remote/ssh/agent_host_link.dart';
import 'package:dsh_app/remote/ssh/remote_bootstrap.dart';
import 'package:dsh_app/remote/ssh/remote_shell.dart';
import 'package:dsh_app/remote/ssh/ssh_transport.dart';
import 'package:flutter_test/flutter_test.dart';

class _Replies implements SshTransport {
  _Replies(this.result);

  final RemoteExecResult result;
  var calls = 0;

  @override
  Future<RemoteExecResult> run(String script, {Duration timeout = const Duration(seconds: 30)}) async {
    calls++;
    return result;
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  const missing = RemoteExecResult(127, '', 'sh: sh: not found');
  const profile = RemoteExecResult(2, 'login banner mentions DSHAPP ready', 'sh: 31: Bad substitution; token=fixture');
  const afterReady = RemoteExecResult(3, 'DSHAPP ready\n', 'write failed');
  for (final (result, kind) in [
    (missing, AgentHostFailure.noShell),
    (profile, AgentHostFailure.failed),
    (afterReady, AgentHostFailure.failed),
  ]) {
    test('agent host distinguishes missing shell, profile failure and abrupt exit: ${result.exitCode}', () async {
      final replies = _Replies(result);
      final link = AgentHostLink(() async => replies);
      await expectLater(
        link.find(),
        throwsA(
          isA<AgentHostException>()
              .having((e) => e.kind, 'kind', kind)
              .having((e) => e.detail ?? '', 'detail', allOf(isNotEmpty, isNot(contains('fixture')))),
        ),
      );
      expect(replies.calls, 1);
      await link.close();
    });
  }

  for (final (result, kind) in [
    (missing, HostLinkErrorKind.noShell),
    (profile, HostLinkErrorKind.dshStartFailed),
    (const RemoteExecResult(0, 'login banner only', ''), HostLinkErrorKind.dshStartFailed),
    (const RemoteExecResult(null, 'DSHAPP home /home/test\n', ''), HostLinkErrorKind.dshStartFailed),
  ]) {
    test('an unconfirmed probe must not launch anything: ${result.exitCode}', () async {
      final replies = _Replies(result);
      await expectLater(
        RemoteDshBootstrap(replies).ensureRunning(),
        throwsA(
          isA<HostLinkError>()
              .having((e) => e.kind, 'kind', kind)
              .having((e) => e.detail, 'detail', isNot(contains('fixture'))),
        ),
      );
      expect(replies.calls, 1);
    });
  }

  test('a missing non-shell command does not mean the login shell is missing', () {
    for (final stderr in ['fish: not found', 'sh: command not found: rg', 'No such file or directory: profile.sh']) {
      expect(RemoteExecResult(127, '', stderr).missingShell, isFalse, reason: stderr);
    }
    for (final stderr in [
      'bash: line 1: sh: command not found',
      'command not found: sh',
      'No such file or directory: /bin/sh',
      'DSH Go found no Git Bash on this Windows host.',
    ]) {
      expect(RemoteExecResult(127, '', stderr).missingShell, isTrue, reason: stderr);
      expect(RemoteExecResult(127, 'DSHAPP ready\n', stderr).missingShell, isFalse);
    }
  });

  test('a healthy empty installation is still a valid result', () async {
    final replies = _Replies(const RemoteExecResult(0, 'DSHAPP home /home/test\n', ''));
    final probe = await RemoteDshBootstrap(replies).probe();
    expect(probe.home, '/home/test');
    expect(probe.reusable, isFalse);
    final link = AgentHostLink(() async => _Replies(const RemoteExecResult(0, 'DSHAPP ready\n', '')));
    final seen = await link.find();
    expect(seen.installed, isNull);
    expect(seen.service, isNull);
    await link.close();
  });
}
