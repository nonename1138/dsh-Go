// Linux contract uses the same SDK code as iOS, not an embedded iOS engine.
import 'dart:convert';
import 'dart:io';

import 'package:dsh_client/dsh_client.dart';

import 'ios_messages_progress_fixture.dart';

Future<void> main() async {
  final launch = DshLaunchUrl.tryParse(
    Platform.environment['DSH_FIXTURE_LAUNCH']!,
  )!;
  if (launch.baseUri.host != '127.0.0.1')
    throw StateError('Fixture host must be loopback');
  final client = await DshClient.connect(
    baseUri: launch.baseUri,
    token: launch.token,
  );
  try {
    await runMessagesProgress(
      client,
      Platform.environment['DSH_FIXTURE_WORKSPACE']!,
      Platform.environment['DSH_FIXTURE_PEER']!,
      (step, data) async => stdout.writeln(jsonEncode({'step': step, ...data})),
    );
  } finally {
    await client.close();
  }
}
