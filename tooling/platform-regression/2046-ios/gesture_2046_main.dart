// Test-only iOS app entry point. Run with the historical app's actual HomeShell,
// ChatScreen, CodeBlock / markdown table renderer, and existing synthetic states.
// The probe observes real pointer packets and rendered state; it sends no input.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:dsh_app/state/balance_state.dart';
import 'package:dsh_app/state/chat_state.dart';
import 'package:dsh_app/ui/chat/chat_screen.dart';
import 'package:dsh_app/ui/common/side_insets.dart';
import 'package:dsh_app/ui/shell/home_shell.dart';
import 'package:dsh_app/ui/shell/quick_panel.dart';
import 'package:dsh_app/ui/shell/sessions_drawer.dart';
import 'package:dsh_app/ui/theme/app_theme.dart';
import 'package:dsh_app/ui/theme/motion.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../chat/support/sample_chat.dart';
import '../shell/adaptive/support.dart' show homeOverrides;

final _code = '```dart\n${'final longLine = "${'x' * 400}";\n' * 3}```';
final _table =
    '| ${List.generate(14, (i) => 'column number $i').join(' | ')} |\n'
    '|${' --- |' * 14}\n'
    '| ${List.generate(14, (i) => 'value $i').join(' | ')} |';
const _plain = 'ordinary text fixture';
final _log = File('${Directory.systemTemp.path}/dsh-2046-native-pointer.jsonl');

// The existing fake DshConnection creates a client eagerly but never needs to
// send a request. Permit constructor configuration; every other operation fails.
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
    _log.writeAsStringSync('{"type":"network-denied"}\n', mode: FileMode.append);
    throw StateError('Unexpected HTTP operation in synthetic UI fixture');
  }
}

class _NoHttp extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) => _NoRequests();
}

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  HttpOverrides.global = _NoHttp();
  final mode = Platform.environment['DSH2046_CONTENT'];
  if (!const ['code', 'table', 'plain'].contains(mode)) {
    throw StateError('Explicit synthetic fixture required');
  }
  if (!_log.existsSync()) _log.createSync();
  final reply = switch (mode) {
    'code' => _code,
    'table' => _table,
    _ => _plain,
  };
  runApp(
    ProviderScope(
      overrides: [
        accountWalletBalanceProvider.overrideWithValue(null),
        ...homeOverrides(
          chat: (_) => ChatState(loading: false, items: [user(1, 'fixture question'), assistant(2, reply)]),
        ),
      ],
      child: MaterialApp(
        debugShowCheckedModeBanner: false,
        theme: buildLightTheme(fluid: true),
        locale: const Locale('en'),
        supportedLocales: const [Locale('en'), Locale('zh', 'CN')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        builder: (context, child) => AppMotionScope(fluid: true, child: MirroredSideInsets(child: child!)),
        home: _Probe(mode: mode!),
      ),
    ),
  );
}

class _Probe extends StatefulWidget {
  const _Probe({required this.mode});
  final String mode;
  @override
  State<_Probe> createState() => _ProbeState();
}

class _ProbeState extends State<_Probe> {
  final _shell = GlobalKey();
  final _status = ValueNotifier<String>('DSH2046 pending');
  Timer? _ticker;
  bool _drawerEver = false, _panelEver = false;
  int _gesture = 0, _endedGesture = 0, _windowSamples = 0;
  bool _touch = false, _startInside = false;
  double _lastDx = 0;
  final StringBuffer _trace = StringBuffer();
  final int _runId = DateTime.now().microsecondsSinceEpoch;
  Offset? _start;
  double _touchSlop = 18;
  Rect _rect = Rect.zero;
  bool _ready = false;

  @override
  void initState() {
    super.initState();
    _ticker = Timer.periodic(const Duration(milliseconds: 32), (_) => _snapshot());
  }

  @override
  void dispose() {
    _ticker?.cancel();
    _flush();
    _status.dispose();
    super.dispose();
  }

  void _append(Map<String, Object?> row) {
    _trace.writeln(jsonEncode({'runId': _runId, 'mode': widget.mode, ...row}));
  }

  void _flush() {
    if (_trace.isEmpty) return;
    _log.writeAsStringSync(_trace.toString(), mode: FileMode.append);
    _trace.clear();
  }

  void _snapshot() {
    final root = _shell.currentContext;
    if (!mounted || root == null) return;
    final candidates = <ScrollableState>[];
    bool drawer = false, panel = false, chatSeen = false;
    void visit(Element element, bool inChat) {
      final widget = element.widget;
      if (widget is Offstage && widget.offstage) return;
      if (widget is Visibility && !widget.visible) return;
      inChat = inChat || widget is ChatScreen;
      chatSeen = chatSeen || inChat;
      if (widget is SessionsDrawer) drawer = true;
      if (widget is QuickPanel) panel = true;
      if (inChat && element is StatefulElement && element.state is ScrollableState) {
        final scroll = element.state as ScrollableState;
        final position = scroll.position;
        if (scroll.axisDirection == AxisDirection.right &&
            position.hasContentDimensions &&
            position.maxScrollExtent > 160) {
          candidates.add(scroll);
        }
      }
      element.visitChildren((child) => visit(child, inChat));
    }

    (root as Element).visitChildren((element) => visit(element, false));
    final view = View.of(context);
    final size = view.physicalSize / view.devicePixelRatio;
    final settings = MediaQuery.maybeGestureSettingsOf(context);
    _touchSlop = computeHitSlop(PointerDeviceKind.touch, settings);
    _drawerEver |= drawer;
    _panelEver |= panel;
    var offset = 0.0, maximum = 0.0;
    _rect = Rect.zero;
    if (candidates.length == 1) {
      final scroll = candidates.single;
      final position = scroll.position;
      final box = scroll.context.findRenderObject();
      if (box is RenderBox && box.hasSize && box.attached) {
        _rect = (box.localToGlobal(Offset.zero) & box.size).intersect(Offset.zero & size);
        offset = position.pixels;
        maximum = position.maxScrollExtent;
      }
    }
    _ready =
        chatSeen &&
        (widget.mode == 'plain'
            ? candidates.isEmpty
            : candidates.length == 1 && _rect.width > 200 && _rect.height > 20 && maximum > 160);
    double round(double x) => double.parse(x.toStringAsFixed(2));
    final row = <String, Object?>{
      'content': widget.mode,
      'ready': _ready,
      'candidates': candidates.length,
      'offset': round(offset),
      'maximum': round(maximum),
      'drawer': drawer,
      'panel': panel,
      'drawerEver': _drawerEver,
      'panelEver': _panelEver,
      'gesture': _gesture,
      'endedGesture': _endedGesture,
      'touch': _touch,
      'startInside': _startInside,
      'lastDx': round(_lastDx),
      'windowSamples': _windowSamples,
      'slop': round(_touchSlop),
      'width': round(size.width),
      'height': round(size.height),
      'left': round(_rect.left),
      'top': round(_rect.top),
      'right': round(_rect.right),
      'bottom': round(_rect.bottom),
      'ios': Platform.isIOS,
      'dpr': view.devicePixelRatio,
    };
    final next = 'DSH2046 ${jsonEncode(row)}';
    if (next != _status.value) {
      _status.value = next;
      _append({'type': 'state', ...row});
      if (_endedGesture == _gesture) _flush();
    }
  }

  void _down(PointerDownEvent event) {
    _start = event.position;
    _gesture += 1;
    _windowSamples = 0;
    _lastDx = 0;
    _touch = event.kind == PointerDeviceKind.touch;
    _startInside = _rect.contains(event.position);
    _drawerEver = false;
    _panelEver = false;
    _append({
      'type': 'down',
      'gesture': _gesture,
      'x': event.position.dx,
      'y': event.position.dy,
      'kind': event.kind.name,
      'timeUs': event.timeStamp.inMicroseconds,
    });
  }

  void _move(PointerMoveEvent event) {
    if (_start == null) return;
    final d = event.position - _start!;
    _lastDx = d.dx;
    if (d.dx >= 8 && d.dx <= _touchSlop && d.dx.abs() > d.dy.abs()) {
      _windowSamples += 1;
    }
    _append({'type': 'move', 'gesture': _gesture, 'dx': d.dx, 'dy': d.dy, 'timeUs': event.timeStamp.inMicroseconds});
  }

  void _end(PointerEvent event) {
    _append({
      'type': event is PointerCancelEvent ? 'cancel' : 'up',
      'gesture': _gesture,
      'timeUs': event.timeStamp.inMicroseconds,
    });
    _endedGesture = _gesture;
    _start = null;
    _flush();
  }

  @override
  Widget build(BuildContext context) => Stack(
    children: [
      Listener(
        behavior: HitTestBehavior.deferToChild,
        onPointerDown: _down,
        onPointerMove: _move,
        onPointerUp: _end,
        onPointerCancel: _end,
        child: HomeShell(
          key: _shell,
          chatBuilder: (openDrawer) => ChatScreen(onOpenDrawer: openDrawer, backdrop: false),
        ),
      ),
      Positioned(
        top: MediaQuery.paddingOf(context).top + 2,
        right: 2,
        child: IgnorePointer(
          child: ValueListenableBuilder<String>(
            valueListenable: _status,
            builder: (context, value, _) => Semantics(
              container: true,
              identifier: 'dsh2046_probe',
              label: value,
              excludeSemantics: true,
              child: const ColoredBox(color: Colors.transparent, child: SizedBox(width: 16, height: 16)),
            ),
          ),
        ),
      ),
    ],
  );
}
