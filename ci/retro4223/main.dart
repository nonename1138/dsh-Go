// Test-only Flutter Android entrypoint. No real host/model or existing storage.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart' show debugPrintSynchronously;
import 'package:flutter/material.dart';

import 'benchmark.dart';

int _networkAttempts = 0;

class _NoHttp extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) {
    _networkAttempts++;
    throw StateError('Unexpected HTTP in synthetic offline fixture');
  }
}

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  HttpOverrides.global = _NoHttp();
  runApp(const MaterialApp(home: _Page()));
}

class _Page extends StatefulWidget {
  const _Page();
  @override
  State<_Page> createState() => _PageState();
}

class _PageState extends State<_Page> {
  String _status = 'Preparing synthetic Android SQLite fixture';
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => unawaited(_run()));
  }

  Future<void> _run() async {
    debugPrintSynchronously('RETRO4223|start|android-native-v1');
    try {
      final report = await runBenchmark();
      verify(_networkAttempts == 0, 'unexpected HTTP attempts');
      report['network_attempts'] = _networkAttempts;
      report['contract'] = 'android-native-v1';
      report['verdict'] = 'verified';
      final encoded = jsonEncode(report);
      verify(
        utf8.encode(encoded).length < 3800,
        'receipt too large for log marker',
      );
      debugPrintSynchronously('RETRO4223|result|$encoded');
      if (mounted) {
        setState(() => _status = 'Synthetic Android SQLite verified');
      }
    } catch (error) {
      // Only the synthetic failure class; no raw exception, path or model data.
      debugPrintSynchronously('RETRO4223|failed|${error.runtimeType}');
      if (mounted) setState(() => _status = 'Inconclusive');
    }
  }

  @override
  Widget build(BuildContext context) =>
      Scaffold(body: Center(child: Text(_status)));
}
