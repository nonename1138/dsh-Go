// Shared by the actual iOS simulator smoke and the separate Linux host contract.
import 'dart:async';

import 'package:dsh_client/dsh_client.dart';

typedef MessagesReport = Future<void> Function(
  String step,
  Map<String, Object?> data,
);

// Opt-in #4399 regression. Same installed native engine, channels, DshClient,
// and session event stream; no OpenAI/pi-ai route and no real provider credentials.
Future<void> _messagesRound(
  DshClient client,
  String workspace,
  String kind,
  MessagesReport report,
) async {
  final session = (await client.createSession(
    cwd: workspace,
    agentPreset: 'standard',
  )).sessionId;
  await client.setModel(
    session,
    provider: 'deepseek-official',
    model: 'deepseek-flash',
    reasoningEffort: 'off',
  );
  final events = StreamIterator(
    client.watch(
      session,
      options: const WatchOptions(
        includeHostEvents: false,
        includeConnectionEvents: false,
      ),
    ),
  );
  final clock = Stopwatch()..start();
  Future<bool> next() =>
      events.moveNext().timeout(const Duration(seconds: 35) - clock.elapsed);
  try {
    while (true) {
      if (!await next())
        throw StateError('$kind could not subscribe to the session');
      if (events.current is SessionSnapshotEvent) break;
    }
    final request = await client.prompt(session, '[DSH_IOS_4399:$kind]');
    var dequeued = false;
    var retries = 0;
    var toolCalls = 0;
    final streamed = StringBuffer();
    var cancelled = false;
    while (await next()) {
      switch (events.current) {
        case UserMessageEvent(:final requestId) when requestId == request:
          dequeued = true;
        case AssistantChunkEvent(chunk: TextDeltaChunk(:final text)):
          // The fixture only sends short synthetic strings.
          if (dequeued) streamed.write(text);
          // Cancel only once, after actual partial text was observed through the
          // real session event stream. No arbitrary delay or simulator gesture.
          if (kind == 'cancel' &&
              !cancelled &&
              streamed.toString() == 'cancel-ready') {
            cancelled = true;
            await client.cancel(session);
          }
        case LlmRetryEvent():
          retries++;
        case ToolCallEvent():
          toolCalls++;
        case TurnEndedEvent(:final reason):
          if (!dequeued)
            throw StateError(
              '$kind ended before the synthetic prompt was dequeued',
            );
          await report('messages $kind', {
            'dequeued': dequeued,
            'kind': reason.kind,
            'code': reason.error?.code,
            'cancelCause': reason.cancelCause,
            'text': streamed.toString(),
            'retries': retries,
            'toolCalls': toolCalls,
          });
          return;
        default:
          break;
      }
    }
    throw StateError('$kind ended before a turn/end');
  } finally {
    await events.cancel();
  }
}

Future<void> runMessagesProgress(
  DshClient client,
  String workspace,
  String modelUrl,
  MessagesReport report,
) async {
  final uri = Uri.parse(modelUrl);
  if (uri.scheme != 'http' ||
      uri.host != '127.0.0.1' ||
      !uri.hasPort ||
      uri.userInfo.isNotEmpty ||
      uri.path != '/v1' ||
      uri.hasQuery ||
      uri.hasFragment) {
    throw StateError(
      'Fixture requires explicit loopback-only Messages endpoint',
    );
  }
  const provider = 'deepseek-official';
  const ns = 'llm-deepseek';
  const ref = 'DSH_GO_4399_SIMULATOR_KEY';
  var installedKey = false;
  try {
    // saveProvider() configures llm-pi-ai, NOT the adapter affected by #4399.
    final route = (await client.listConfigurableProviders()).singleWhere(
      (p) => p.provider == provider,
    );
    if (route.settingsNs != ns ||
        !route.hasSettingsAddress ||
        route.settingsPath.isNotEmpty) {
      throw StateError('Expected the built-in llm-deepseek API-key route');
    }
    final section = await client.settingsSection(ns);
    if (section == null || !section.writable)
      throw StateError('The fixture provider is not writable');
    final configured = await client.mutateSettings(ns, [
      SettingsOp.set(['baseURL'], modelUrl),
      const SettingsOp.set(['apiKeyEnv'], ref),
      const SettingsOp.set(['streamIdleTimeoutMs'], 2000),
      const SettingsOp.set(['thinking'], 'disabled'),
      const SettingsOp.set(['reasoningEffort'], 'off'),
      const SettingsOp.set(
        ['retryPolicy'],
        {'mode': 'normal', 'maxRetries': 0},
      ),
    ], expectedRevision: section.revision);
    if (configured.value['baseURL'] != modelUrl ||
        configured.value['apiKeyEnv'] != ref ||
        configured.value['streamIdleTimeoutMs'] != 2000 ||
        (configured.value['retryPolicy'] as Map?)?['maxRetries'] != 0) {
      throw StateError(
        'The explicit loopback provider config was not accepted',
      );
    }
    await client.setProviderKey('dsh-go-4399-simulator-placeholder', ref: ref);
    installedKey = true;
    await report('messages settings', {
      'provider': provider,
      'idleMs': configured.value['streamIdleTimeoutMs'],
    });
    for (final kind in ['ping', 'comment', 'unknown', 'progress', 'cancel']) {
      await _messagesRound(client, workspace, kind, report);
    }
  } finally {
    if (installedKey) await client.clearProviderKey(ref: ref);
  }
}
