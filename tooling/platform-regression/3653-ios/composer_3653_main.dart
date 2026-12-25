// Test-only iOS app entry point: actual ChatScreen/Composer, with synthetic
// selected conversations. There is no engine, account, network, or fake keyboard.
// XCTest taps the actual field and an actual software-keyboard key. The probe
// observes focus, real FlutterView insets and actual rendered bounds only.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:dsh_app/state/agents_state.dart';
import 'package:dsh_app/state/balance_state.dart';
import 'package:dsh_app/state/chat_state.dart';
import 'package:dsh_app/state/features_state.dart' show jobsProvider;
import 'package:dsh_app/state/session_detail_state.dart';
import 'package:dsh_app/state/settings_state.dart';
import 'package:dsh_app/ui/chat/chat_screen.dart';
import 'package:dsh_app/ui/chat/composer.dart';
import 'package:dsh_app/ui/chat/widgets/attachments.dart' show AttachButton;
import 'package:dsh_app/ui/common/side_insets.dart';
import 'package:dsh_app/ui/theme/app_theme.dart';
import 'package:dsh_app/ui/theme/motion.dart';
import 'package:dsh_client/dsh_client.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../chat/support/harness.dart';
import '../chat/support/sample_chat.dart';

final _log = File(
  '${Directory.systemTemp.path}/dsh-3653-native-keyboard.jsonl',
);
void _row(Map<String, Object?> row) =>
    _log.writeAsStringSync('${jsonEncode(row)}\n', mode: FileMode.append);

class _NoRequests implements HttpClient {
  @override
  Duration? connectionTimeout;
  @override
  Duration idleTimeout = const Duration(seconds: 15);
  @override
  bool autoUncompress = true;
  @override
  void close({bool force = false}) {}
  @override
  dynamic noSuchMethod(Invocation invocation) {
    _row({'type': 'network-denied'});
    throw StateError('Unexpected HTTP operation in synthetic keyboard fixture');
  }
}

class _NoHttp extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) => _NoRequests();
}

class _Panels extends SessionPanelsController {
  _Panels(super.sessionId);
  @override
  SessionPanels build() => SessionPanels.empty;
}

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  HttpOverrides.global = _NoHttp();
  final mode = Platform.environment['DSH3653_MODE'];
  if (mode == null || !const ['child', 'parent'].contains(mode)) {
    throw StateError('Explicit child/parent synthetic fixture required');
  }
  final id = 'fixture-3653-$mode';
  final harness = ChatHarness(
    session: id,
    states: {
      id: ChatState(
        loading: false,
        title: 'Synthetic conversation',
        items: [user(1, 'Fixture question'), assistant(2, 'Fixture answer')],
      ),
    },
    settings: const AppSettings(loaded: true),
    extra: [
      sessionPanelsProvider.overrideWith2(_Panels.new),
      jobsProvider.overrideWith((ref, id) => Stream.value(const <JobInfo>[])),
      subagentParentProvider.overrideWith(
        (ref, id) => mode == 'child'
            ? SubagentParent(
                address: SubagentAddress(
                  parentSessionId: 'fixture-parent',
                  childSessionId: id,
                  mode: SubagentMode.continuable,
                ),
                label: 'Fixture child',
                parentTitle: 'Fixture parent',
              )
            : null,
      ),
    ],
  );
  runApp(
    ProviderScope(
      overrides: [
        accountWalletBalanceProvider.overrideWithValue(null),
        ...harness.overrides,
      ],
      child: MaterialApp(
        debugShowCheckedModeBanner: false,
        theme: buildLightTheme(fluid: true),
        locale: const Locale('en'),
        supportedLocales: const [Locale('en'), Locale('zh', 'CN')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        builder: (context, child) => AppMotionScope(
          fluid: true,
          child: MirroredSideInsets(child: child!),
        ),
        home: _Probe(mode: mode, harness: harness, sessionId: id),
      ),
    ),
  );
}

class _Probe extends StatefulWidget {
  const _Probe({
    required this.mode,
    required this.harness,
    required this.sessionId,
  });
  final String mode, sessionId;
  final ChatHarness harness;
  @override
  State<_Probe> createState() => _ProbeState();
}

class _ProbeState extends State<_Probe> {
  final _chat = GlobalKey();
  final _status = ValueNotifier<String>('DSH3653 pending');
  final _runId = DateTime.now().microsecondsSinceEpoch;
  Timer? _ticker;
  int _taps = 0, _endedTaps = 0, _releases = 0;
  bool _insideField = false, _touch = false;
  Rect _fieldRect = Rect.zero;
  String _last = '';

  @override
  void initState() {
    super.initState();
    _ticker = Timer.periodic(
      const Duration(milliseconds: 50),
      (_) => _snapshot(),
    );
  }

  @override
  void dispose() {
    _ticker?.cancel();
    _status.dispose();
    super.dispose();
  }

  void _trace(Map<String, Object?> row) =>
      _row({'runId': _runId, 'mode': widget.mode, ...row});

  Rect? _rect(Element element) {
    final box = element.findRenderObject();
    if (box is! RenderBox || !box.attached || !box.hasSize) return null;
    return box.localToGlobal(Offset.zero) & box.size;
  }

  void _snapshot() {
    final root = _chat.currentContext;
    if (!mounted || root is! Element) return;
    final composers = <Element>[],
        fields = <Element>[],
        plus = <Element>[],
        models = <Element>[];
    void visit(Element element, bool insideComposer) {
      final current = element.widget;
      if (current is Offstage && current.offstage) return;
      if (current is Visibility && !current.visible) return;
      if (current is Composer) {
        composers.add(element);
        insideComposer = true;
      }
      if (insideComposer) {
        if (current is TextField) fields.add(element);
        if (current is AttachButton) plus.add(element);
        if (current.key == const ValueKey('composer-model'))
          models.add(element);
      }
      element.visitChildren((child) => visit(child, insideComposer));
    }

    visit(root, false);
    if (composers.length != 1 || fields.length != 1 || plus.length != 1) return;
    final c = composers.single.widget as Composer;
    final field = fields.single.widget as TextField;
    final composerRect = _rect(composers.single);
    final fieldRect = _rect(fields.single);
    final plusRect = _rect(plus.single);
    if (composerRect == null || fieldRect == null || plusRect == null) return;
    _fieldRect = fieldRect;
    final view = View.of(context);
    final size = view.physicalSize / view.devicePixelRatio;
    final inset = view.viewInsets.bottom / view.devicePixelRatio;
    double r(double n) => double.parse(n.toStringAsFixed(2));
    final result = <String, Object?>{
      'ready':
          fieldRect.width > 80 &&
          fieldRect.height > 20 &&
          composerRect.width > 100,
      'runId': _runId,
      'mode': widget.mode,
      'ios': Platform.isIOS,
      'width': r(size.width),
      'height': r(size.height),
      'dpr': view.devicePixelRatio,
      'fieldLeft': r(fieldRect.left),
      'fieldTop': r(fieldRect.top),
      'fieldRight': r(fieldRect.right),
      'fieldBottom': r(fieldRect.bottom),
      'fieldWidth': r(fieldRect.width),
      'composerHeight': r(composerRect.height),
      'plusTop': r(plusRect.top),
      'plusBottom': r(plusRect.bottom),
      'hasFocus': field.focusNode?.hasFocus ?? false,
      'draft': field.controller?.text ?? '',
      'keyboardInset': r(inset),
      'footer': c.footer != null,
      'modelWidgets': models.length,
      'taps': _taps,
      'endedTaps': _endedTaps,
      'insideField': _insideField,
      'touch': _touch,
      'releaseCount': _releases,
      'sentCount':
          widget.harness.controllers[widget.sessionId]?.sent.length ?? 0,
    };
    final encoded = jsonEncode(result);
    if (encoded == _last) return;
    _last = encoded;
    _trace({'type': 'state', ...result});
    _status.value = 'DSH3653 $encoded';
  }

  void _down(PointerDownEvent event) {
    _taps++;
    _insideField = _fieldRect.contains(event.position);
    _touch = event.kind == PointerDeviceKind.touch;
    _trace({
      'type': 'down',
      'tap': _taps,
      'insideField': _insideField,
      'kind': event.kind.name,
      'x': event.position.dx,
      'y': event.position.dy,
      'timeUs': event.timeStamp.inMicroseconds,
    });
  }

  void _up(PointerUpEvent event) {
    _endedTaps = _taps;
    _trace({
      'type': 'up',
      'tap': _taps,
      'kind': event.kind.name,
      'timeUs': event.timeStamp.inMicroseconds,
    });
  }

  void _release() {
    // Explicit fixture-only stimulus for focus relinquishment; never injected
    // viewInsets/keyboard metrics or test text. This is NOT an app affordance.
    _releases++;
    _trace({'type': 'release', 'count': _releases});
    FocusManager.instance.primaryFocus?.unfocus();
  }

  @override
  Widget build(BuildContext context) => Stack(
    children: [
      Listener(
        behavior: HitTestBehavior.deferToChild,
        onPointerDown: _down,
        onPointerUp: _up,
        child: ChatScreen(key: _chat, backdrop: false),
      ),
      Positioned(
        top: MediaQuery.paddingOf(context).top + 2,
        right: 2,
        child: IgnorePointer(
          child: ValueListenableBuilder<String>(
            valueListenable: _status,
            builder: (context, value, _) => Semantics(
              container: true,
              identifier: 'dsh3653_probe',
              label: value,
              excludeSemantics: true,
              child: const SizedBox(width: 16, height: 16),
            ),
          ),
        ),
      ),
      Positioned(
        top: MediaQuery.paddingOf(context).top + 70,
        right: 12,
        child: Semantics(
          identifier: 'dsh3653_release',
          child: Material(
            color: Colors.white,
            child: TextButton(
              onPressed: _release,
              child: const Text('Fixture release focus'),
            ),
          ),
        ),
      ),
    ],
  );
}
