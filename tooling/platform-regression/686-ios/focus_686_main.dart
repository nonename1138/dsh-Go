// Test-only native simulator entry; actual app Composer, public viewer routes,
// Flutter platform TextInput and iOS keyboard. No engine/network or real files.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:dsh_app/l10n/l10n.dart';
import 'package:dsh_app/state/artifact_files.dart';
import 'package:dsh_app/state/artifacts.dart';
import 'package:dsh_app/state/attachments.dart';
import 'package:dsh_app/state/balance_state.dart';
import 'package:dsh_app/state/workspace_state.dart';
import 'package:dsh_app/ui/chat/artifact_preview.dart';
import 'package:dsh_app/ui/chat/composer.dart';
import 'package:dsh_app/ui/chat/dsh_ui/dsh_ui_blocks.dart' show ViewerPicture;
import 'package:dsh_app/ui/chat/media/media_viewer.dart';
import 'package:dsh_app/ui/chat/render/markdown_image.dart';
import 'package:dsh_app/ui/chat/widgets/attachments.dart';
import 'package:dsh_app/ui/chat/widgets/image_gallery.dart';
import 'package:dsh_app/ui/common/side_insets.dart';
import 'package:dsh_app/ui/theme/theme.dart';
import 'package:dsh_client/dsh_client.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

const cases = ['plugin', 'generated', 'markdown', 'artifact', 'single', 'gallery', 'attachment'];
const draft = 'synthetic retained draft';
final bytes = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAYAAACp8Z5+AAAAEklEQVR4nGPwTt/yHxkzkC4AAAPnJlH/osXzAAAAAElFTkSuQmCC',
);
final trace = File('${Directory.systemTemp.path}/dsh-686-focus.jsonl');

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
    trace.writeAsStringSync('{"type":"network-denied"}\n', mode: FileMode.append, flush: true);
    throw StateError('Unexpected network in the synthetic focus fixture');
  }
}

class _NoHttp extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) => _NoRequests();
}

class _Pictures implements WorkspaceImageReader {
  @override
  Future<LoadedImage> read(String sessionId, String path) async => RasterImage(MemoryImage(bytes));
}

class _ArtifactFiles extends ArtifactFiles {
  _ArtifactFiles(this.file) : super(connection: null, channel: const FilesChannel());
  final File file;

  @override
  bool get isLocal => true;

  @override
  Future<File> materialize(
    String sessionId,
    Artifact artifact, {
    void Function(double? progress)? onProgress,
    int maxBytes = maxRemoteArtifactBytes,
    bool asked = false,
  }) async => file;
}

// Observe only actual Navigator transitions. No substitute route or manual pop.
class _Routes extends NavigatorObserver {
  int pushed = 0;
  int popped = 0;
  Route<dynamic>? current;
  String viewerRoute = '';
  VoidCallback? onPop;
  @override
  void didPush(Route<dynamic> route, Route<dynamic>? previousRoute) {
    current = route;
    if (previousRoute != null) {
      pushed++;
      viewerRoute = route.runtimeType.toString();
    }
    super.didPush(route, previousRoute);
  }

  @override
  void didPop(Route<dynamic> route, Route<dynamic>? previousRoute) {
    current = previousRoute;
    popped++;
    onPop?.call();
    super.didPop(route, previousRoute);
  }
}

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  if (!Platform.isIOS) throw StateError('Native iOS simulator required');
  HttpOverrides.global = _NoHttp();
  // Exact production locale lookup, not Material widgets' locale alone.
  AppLocale.use(AppLocale.en);
  final mode = Platform.environment['DSH686_CASE'];
  if (!cases.contains(mode)) throw StateError('Explicit synthetic test case required');
  final local = Directory.systemTemp.createTempSync('dsh-686-synthetic-');
  final file = File('${local.path}/fixture.png')..writeAsBytesSync(bytes);
  runApp(
    ProviderScope(
      overrides: [
        accountWalletBalanceProvider.overrideWithValue(null),
        sessionImageProvider.overrideWith((ref, key) async => bytes),
        workspaceSourceProvider.overrideWith((ref, id) => null),
        workspaceImageReaderProvider.overrideWithValue(CachedImageReader(_Pictures())),
        artifactFilesProvider.overrideWithValue(_ArtifactFiles(file)),
      ],
      child: _Fixture(mode: mode!),
    ),
  );
}

class _Fixture extends StatefulWidget {
  const _Fixture({required this.mode});
  final String mode;
  @override
  State<_Fixture> createState() => _FixtureState();
}

class _FixtureState extends State<_Fixture> with WidgetsBindingObserver {
  final input = TextEditingController();
  final focus = FocusNode();
  final navigator = GlobalKey<NavigatorState>();
  final routes = _Routes();
  final status = ValueNotifier<String>('DSH686 pending');
  final runId = DateTime.now().microsecondsSinceEpoch;
  Timer? ticker;
  BuildContext? viewContext;
  int serial = 0, touches = 0, hides = 0, popTouches = -1;
  double returnedInsetMax = 0;
  bool returnedFocusEver = false;
  String? last;

  @override
  void initState() {
    super.initState();
    routes.onPop = () {
      popTouches = touches;
      returnedInsetMax = 0;
      returnedFocusEver = false;
    };
    WidgetsBinding.instance.addObserver(this);
    focus.addListener(_focusChanged);
    ticker = Timer.periodic(const Duration(milliseconds: 40), (_) => _snapshot());
  }

  void _focusChanged() {
    if (routes.popped == 1 && popTouches == touches && focus.hasFocus) {
      returnedFocusEver = true;
    }
    WidgetsBinding.instance.addPostFrameCallback((_) => _snapshot());
  }

  @override
  void didChangeMetrics() {
    final ctx = viewContext;
    if (mounted && ctx != null && routes.popped == 1 && popTouches == touches) {
      final view = View.of(ctx);
      final inset = view.viewInsets.bottom / view.devicePixelRatio;
      if (inset > returnedInsetMax) returnedInsetMax = inset;
    }
    WidgetsBinding.instance.addPostFrameCallback((_) => _snapshot());
  }

  @override
  void dispose() {
    ticker?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    focus.removeListener(_focusChanged);
    input.dispose();
    focus.dispose();
    status.dispose();
    super.dispose();
  }

  void _record(Map<String, Object?> row) {
    trace.writeAsStringSync(
      '${jsonEncode({'runId': runId, 'mode': widget.mode, ...row})}\n',
      mode: FileMode.append,
      flush: true,
    );
  }

  void _snapshot() {
    final ctx = viewContext;
    final root = navigator.currentContext;
    if (!mounted || ctx == null || root == null) return;
    final view = View.of(ctx);
    final size = view.physicalSize / view.devicePixelRatio;
    final inset = view.viewInsets.bottom / view.devicePixelRatio;
    final afterReturn = routes.popped == 1 && popTouches == touches;
    if (afterReturn) {
      returnedFocusEver |= focus.hasFocus;
      if (inset > returnedInsetMax) returnedInsetMax = inset;
    }
    final kinds = <String>{};
    void visit(Element element) {
      final w = element.widget;
      if (w is Offstage && w.offstage || w is Visibility && !w.visible) return;
      if (w is ArtifactPreviewPage) kinds.add('ArtifactPreviewPage');
      if (w is MediaViewerPage) kinds.add('MediaViewerPage');
      if (w is ImageViewerPage) kinds.add('ImageViewerPage');
      if (w is ImagePager) kinds.add('ImagePager');
      element.visitChildren(visit);
    }

    (root as Element).visitChildren(visit);
    final viewer = kinds.toList()..sort();
    final row = <String, Object?>{
      'ready': routes.current != null,
      'focus': focus.hasFocus,
      'inset': double.parse(inset.toStringAsFixed(1)),
      'draft': input.text,
      'touches': touches,
      'hides': hides,
      'pushed': routes.pushed,
      'popped': routes.popped,
      'route': routes.viewerRoute,
      'viewers': viewer,
      'returnedFocusEver': returnedFocusEver,
      'returnedInsetMax': double.parse(returnedInsetMax.toStringAsFixed(1)),
      'ios': Platform.isIOS,
      'locale': AppLocale.current.languageCode,
      'backLabel': ctx.l10n.commonBack,
      'closeLabel': ctx.l10n.commonClose,
      'width': size.width,
      'height': size.height,
    };
    final encoded = jsonEncode(row);
    if (encoded == last) return;
    last = encoded;
    serial++;
    final sample = {'runId': runId, 'mode': widget.mode, 'serial': serial, ...row};
    status.value = 'DSH686 ${jsonEncode(sample)}';
    _record({'type': 'state', 'serial': serial, ...row});
  }

  Future<void> _hide() async {
    // Invoke the REAL Flutter platform text-input channel, not TestTextInput.
    // This isolates the historical hidden-IME/retained-focus precondition.
    await SystemChannels.textInput.invokeMethod<void>('TextInput.hide');
    hides++;
    _snapshot();
  }

  Future<void> _open(BuildContext context) async {
    final image = MemoryImage(bytes);
    final one = [ViewerImage(name: '${widget.mode}.png', image: image)];
    switch (widget.mode) {
      case 'plugin':
        await openPictureViewer(
          context,
          pictures: [ViewerPicture(image: image, name: 'plugin.png')],
        );
      case 'generated':
        await openMediaViewer(
          context,
          sessionId: 'synthetic-session',
          meta: const MediaMeta(
            kind: MediaKind.image,
            items: [MediaItem(path: '/fixture/generated.png', mime: 'image/png', width: 4, height: 4)],
          ),
          reader: CachedImageReader(_Pictures()),
        );
      case 'markdown':
        await openPreview(context, ImageViewerPage.gallery(images: one));
      case 'artifact':
        await Navigator.of(context).push(
          ArtifactPreviewPage.route(
            sessionId: 'synthetic-session',
            artifact: const Artifact(
              path: '/fixture/artifact.png',
              origin: ArtifactOrigin.linked,
              turn: 1,
              snapshotImage: true,
            ),
          ),
        );
      case 'single':
        await Navigator.of(context).push(ImageViewerPage.route(title: 'single.png', image: image));
      case 'gallery':
        await Navigator.of(context).push(ImageViewerPage.galleryRoute(images: one));
      case 'attachment':
        await openAttachmentGallery(context, one);
      default:
        throw StateError('Unknown fixture');
    }
  }

  Widget _button(String id, String label, VoidCallback onTap) => Semantics(
    identifier: id,
    label: label,
    button: true,
    child: GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: onTap,
      child: Container(padding: const EdgeInsets.all(12), color: Colors.blue.shade100, child: Text(label)),
    ),
  );

  @override
  Widget build(BuildContext context) => MaterialApp(
    navigatorKey: navigator,
    navigatorObservers: [routes],
    debugShowCheckedModeBanner: false,
    theme: buildLightTheme(),
    darkTheme: buildDarkTheme(),
    themeMode: ThemeMode.light,
    locale: AppLocale.en,
    supportedLocales: AppLocale.supported,
    localizationsDelegates: [L10n.delegate, ...GlobalMaterialLocalizations.delegates],
    builder: (context, child) {
      viewContext = context;
      return MirroredSideInsets(
        child: Stack(
          children: [
            Listener(
              behavior: HitTestBehavior.deferToChild,
              onPointerDown: (event) {
                if (event.kind == PointerDeviceKind.touch) touches++;
                _record({'type': 'pointer', 'kind': event.kind.name, 'touches': touches});
              },
              child: child!,
            ),
            Positioned(
              top: 2,
              right: 2,
              child: IgnorePointer(
                child: ValueListenableBuilder<String>(
                  valueListenable: status,
                  builder: (_, value, _) => Semantics(
                    container: true,
                    identifier: 'dsh686_probe',
                    label: value,
                    excludeSemantics: true,
                    child: const ColoredBox(color: Colors.transparent, child: SizedBox(width: 16, height: 16)),
                  ),
                ),
              ),
            ),
          ],
        ),
      );
    },
    home: Scaffold(
      body: SafeArea(
        child: Builder(
          builder: (context) => Column(
            children: [
              // Group only fixture controls with the app editor so a button
              // does not preemptively clear the exact focus being examined.
              TextFieldTapRegion(
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                  children: [
                    _button('dsh686_hide', 'Hide keyboard', () => unawaited(_hide())),
                    _button('dsh686_open', 'Open preview', () => unawaited(_open(context))),
                  ],
                ),
              ),
              Expanded(child: Center(child: Image.memory(bytes, width: 60, height: 60))),
              Composer(
                controller: input,
                focusNode: focus,
                connected: true,
                running: false,
                busy: false,
                onSend: () {},
                onStop: () {},
                placeholder: 'Synthetic draft',
              ),
            ],
          ),
        ),
      ),
    ),
  );
}
