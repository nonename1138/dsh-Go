import 'dart:async';
import 'dart:io';

import 'package:dsh_app/state/artifact_files.dart';
import 'package:dsh_app/state/artifacts.dart';
import 'package:dsh_app/state/workspace_state.dart';
import 'package:dsh_app/ui/chat/artifact_preview.dart';
import 'package:dsh_app/ui/chat/dsh_ui/dsh_ui_blocks.dart' show ViewerPicture;
import 'package:dsh_app/ui/chat/media/media_viewer.dart';
import 'package:dsh_app/ui/chat/render/markdown_image.dart';
import 'package:dsh_app/state/attachments.dart';
import 'package:dsh_app/ui/chat/composer.dart';
import 'package:dsh_app/ui/chat/widgets/attachments.dart';
import 'package:dsh_app/ui/chat/widgets/image_gallery.dart';
import 'package:dsh_app/ui/theme/app_icons.dart';
import 'package:dsh_client/dsh_client.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/harness.dart';

class _Rig {
  final input = TextEditingController(text: '未发送的草稿');
  final focus = FocusNode();
  late BuildContext context;

  Future<void> pump(WidgetTester tester, {ArtifactFiles? files}) async {
    usePhoneView(tester);
    mockClipboard(tester);
    await tester.pumpWidget(
      testApp(
        Scaffold(
          body: Builder(
            builder: (context) {
              this.context = context;
              return Column(
                children: [
                  Expanded(
                    child: Center(
                      child: SentAttachments.echoed(
                        sessionId: 'synthetic-session',
                        images: [
                          ImageAttachment(
                            attachmentId: 'synthetic-image',
                            mediaType: 'image/png',
                            name: 'synthetic.png',
                            width: 120,
                            height: 120,
                          ),
                        ],
                        files: const [],
                      ),
                    ),
                  ),
                  Composer(
                    controller: input,
                    focusNode: focus,
                    connected: true,
                    running: false,
                    busy: false,
                    onSend: () {},
                    onStop: () {},
                  ),
                ],
              );
            },
          ),
        ),
        overrides: [
          sessionImageProvider.overrideWith((ref, key) async => tinyPng),
          workspaceSourceProvider.overrideWith((ref, id) => null),
          workspaceImageReaderProvider.overrideWithValue(CachedImageReader(_SyntheticPictures())),
          if (files != null) artifactFilesProvider.overrideWithValue(files),
        ],
      ),
    );
    await pumpFrames(tester);
  }

  void dispose() {
    focus.dispose();
    input.dispose();
  }
}

class _SyntheticPictures implements WorkspaceImageReader {
  @override
  Future<LoadedImage> read(String sessionId, String path) async => RasterImage(MemoryImage(tinyPng));
}

class _SyntheticArtifactFiles extends ArtifactFiles {
  _SyntheticArtifactFiles(this.file) : super(connection: null, channel: const FilesChannel());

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

/// Real route transition with a hidden keyboard that can still own a
/// focus-history entry. The route must not resurrect it when it is popped.
Future<void> _checkViewer(
  WidgetTester tester,
  Future<void> Function(BuildContext) open,
  Finder view, {
  ArtifactFiles? files,
}) async {
  final rig = _Rig();
  addTearDown(rig.dispose);
  await rig.pump(tester, files: files);
  await tester.showKeyboard(find.byType(TextField));
  tester.testTextInput.hide();
  await tester.pump();
  expect(rig.focus.hasFocus, isTrue);
  expect(tester.testTextInput.isVisible, isFalse);
  unawaited(open(rig.context));
  await pumpFrames(tester, 8);
  expect(view, findsOneWidget);
  expect(rig.focus.hasFocus, isFalse);
  expect(tester.testTextInput.isVisible, isFalse);
  await tester.binding.handlePopRoute();
  await pumpFrames(tester, 8);
  expect(view, findsNothing);
  expect(
    {'focused': rig.focus.hasFocus, 'keyboardVisible': tester.testTextInput.isVisible, 'draft': rig.input.text},
    {'focused': false, 'keyboardVisible': false, 'draft': '未发送的草稿'},
  );
  expect(tester.takeException(), isNull);
}

void main() {
  for (final hiddenKeyboard in [false, true]) {
    for (final systemBack in [false, true]) {
      testWidgets('attachment viewer ${systemBack ? 'system back' : 'close'} keeps input inactive after '
          '${hiddenKeyboard ? 'keyboard-only dismissal' : 'explicit unfocus'}', (tester) async {
        final rig = _Rig();
        addTearDown(rig.dispose);
        await rig.pump(tester);
        await tester.showKeyboard(find.byType(TextField));
        expect(rig.focus.hasFocus, isTrue);
        if (hiddenKeyboard) {
          // A hidden Android keyboard need not clear Flutter's focused child.
          tester.testTextInput.hide();
        } else {
          rig.focus.unfocus();
        }
        await tester.pump();
        expect(tester.testTextInput.isVisible, isFalse);
        expect(rig.focus.hasFocus, hiddenKeyboard);

        await tester.tap(find.bySemanticsLabel('图片'));
        await pumpFrames(tester);
        expect(find.byType(ImagePager), findsOneWidget);
        expect(rig.focus.hasFocus, isFalse);
        expect(tester.testTextInput.isVisible, isFalse);
        if (systemBack) {
          await tester.binding.handlePopRoute();
        } else {
          await tester.tap(find.byIcon(AppIcons.close));
        }
        await pumpFrames(tester);

        expect(find.byType(ImagePager), findsNothing);
        expect(
          {'focused': rig.focus.hasFocus, 'keyboardVisible': tester.testTextInput.isVisible, 'draft': rig.input.text},
          {'focused': false, 'keyboardVisible': false, 'draft': '未发送的草稿'},
        );
        expect(tester.takeException(), isNull);
      });
    }
  }

  testWidgets('#686 related: a plugin picture viewer must not restore a hidden keyboard', (tester) async {
    await _checkViewer(
      tester,
      (context) => openPictureViewer(
        context,
        pictures: [ViewerPicture(image: MemoryImage(tinyPng), name: 'plugin.png')],
      ),
      find.byType(MediaViewerPage),
    );
  });

  testWidgets('#686 related: a generated image viewer must not restore a hidden keyboard', (tester) async {
    await _checkViewer(
      tester,
      (context) => openMediaViewer(
        context,
        sessionId: 'synthetic-session',
        meta: const MediaMeta(
          kind: MediaKind.image,
          items: [MediaItem(path: '/fixture/generated.png', mime: 'image/png', width: 1, height: 1)],
        ),
        reader: CachedImageReader(_SyntheticPictures()),
      ),
      find.byType(MediaViewerPage),
    );
  });

  testWidgets('#686 related: the Markdown/tool image preview must not restore a hidden keyboard', (tester) async {
    await _checkViewer(
      tester,
      (context) => openPreview(
        context,
        ImageViewerPage.gallery(
          images: [ViewerImage(name: 'tool.png', image: MemoryImage(tinyPng))],
        ),
      ),
      find.byType(ImageViewerPage),
    );
  });

  testWidgets('#686 related: the artifact route must not restore a hidden keyboard', (tester) async {
    final dir = Directory.systemTemp.createTempSync('preview-focus-fixture-');
    addTearDown(() => dir.deleteSync(recursive: true));
    final file = File('${dir.path}/artifact.png')..writeAsBytesSync(tinyPng);
    await _checkViewer(
      tester,
      (context) => Navigator.of(context).push(
        ArtifactPreviewPage.route(
          sessionId: 'synthetic-session',
          artifact: const Artifact(
            path: '/fixture/artifact.png',
            origin: ArtifactOrigin.linked,
            turn: 1,
            snapshotImage: true,
          ),
        ),
      ),
      find.byType(ArtifactPreviewPage),
      files: _SyntheticArtifactFiles(file),
    );
  });

  testWidgets('#686 related: legacy single-image route must not restore a hidden keyboard', (tester) async {
    await _checkViewer(
      tester,
      (context) => Navigator.of(context).push(ImageViewerPage.route(title: 'legacy.png', image: MemoryImage(tinyPng))),
      find.byType(ImageViewerPage),
    );
  });

  testWidgets('#686 related: legacy gallery route must not restore a hidden keyboard', (tester) async {
    await _checkViewer(
      tester,
      (context) => Navigator.of(context).push(
        ImageViewerPage.galleryRoute(
          images: [ViewerImage(name: 'legacy.png', image: MemoryImage(tinyPng))],
        ),
      ),
      find.byType(ImageViewerPage),
    );
  });

  testWidgets('#686 related: constructing a preview route does not clear focus before it is pushed', (tester) async {
    final rig = _Rig();
    addTearDown(rig.dispose);
    await rig.pump(tester);
    await tester.showKeyboard(find.byType(TextField));
    final route = ImageViewerPage.route(title: 'later.png', image: MemoryImage(tinyPng));
    await tester.pump();
    expect(rig.focus.hasFocus, isTrue);
    expect(tester.testTextInput.isVisible, isTrue);
    unawaited(Navigator.of(rig.context).push(route));
    await pumpFrames(tester, 8);
    expect(find.byType(ImageViewerPage), findsOneWidget);
    await tester.binding.handlePopRoute();
    await pumpFrames(tester, 8);
    // The earlier construction had no effect on the editor or the contents.
    expect(rig.input.text, '未发送的草稿');
  });

  testWidgets('#686 related: returning to an ordinary control preserves its focus', (tester) async {
    usePhoneView(tester);
    final focus = FocusNode();
    addTearDown(focus.dispose);
    late BuildContext context;
    await tester.pumpWidget(
      testApp(
        Builder(
          builder: (c) {
            context = c;
            return Scaffold(
              body: TextButton(focusNode: focus, onPressed: () {}, child: const Text('普通操作')),
            );
          },
        ),
      ),
    );
    focus.requestFocus();
    await tester.pump();
    expect(focus.hasFocus, isTrue);
    unawaited(Navigator.of(context).push(ImageViewerPage.route(title: 'picture.png', image: MemoryImage(tinyPng))));
    await pumpFrames(tester, 8);
    expect(focus.hasFocus, isFalse);
    await tester.binding.handlePopRoute();
    await pumpFrames(tester, 8);
    expect(focus.hasFocus, isTrue, reason: 'only the previous editor needs its focus history forgotten');
    expect(tester.testTextInput.isVisible, isFalse);
  });

  testWidgets('#686 related: an independent navigator does not clear this editor', (tester) async {
    usePhoneView(tester);
    final focus = FocusNode();
    addTearDown(focus.dispose);
    final other = GlobalKey<NavigatorState>();
    await tester.pumpWidget(
      testApp(
        Scaffold(
          body: Row(
            children: [
              Expanded(child: TextField(focusNode: focus)),
              Expanded(
                child: Navigator(
                  key: other,
                  requestFocus: false,
                  onGenerateRoute: (_) => MaterialPageRoute<void>(builder: (_) => const Center(child: Text('独立页面'))),
                ),
              ),
            ],
          ),
        ),
      ),
    );
    await tester.showKeyboard(find.byType(TextField));
    expect(focus.hasFocus, isTrue);
    unawaited(other.currentState!.push(ImageViewerPage.route(title: 'other.png', image: MemoryImage(tinyPng))));
    await pumpFrames(tester, 8);
    expect(find.byType(ImageViewerPage), findsOneWidget);
    expect(focus.hasFocus, isTrue);
    expect(tester.testTextInput.isVisible, isTrue);
    other.currentState!.pop();
    await pumpFrames(tester, 8);
    expect(focus.hasFocus, isTrue);
  });

  testWidgets('#686 related: inline preview placement leaves focus to its host', (tester) async {
    usePhoneView(tester);
    final focus = FocusNode();
    addTearDown(focus.dispose);
    late BuildContext context;
    Widget? seen;
    await tester.pumpWidget(
      testApp(
        PreviewHost(
          show: (page) => seen = page,
          child: Builder(
            builder: (c) {
              context = c;
              return Scaffold(body: TextField(focusNode: focus));
            },
          ),
        ),
      ),
    );
    await tester.showKeyboard(find.byType(TextField));
    final page = ImageViewerPage(title: 'inline.png', image: MemoryImage(tinyPng));
    await openPreview(context, page);
    await tester.pump();
    expect(seen, same(page));
    expect(focus.hasFocus, isTrue, reason: 'inline preview is not a navigator route transition');
    expect(tester.testTextInput.isVisible, isTrue);
  });

  testWidgets('an empty attachment gallery does not change composer focus', (tester) async {
    final rig = _Rig();
    addTearDown(rig.dispose);
    await rig.pump(tester);
    await tester.showKeyboard(find.byType(TextField));

    await openAttachmentGallery(rig.context, const []);
    await tester.pump();

    expect(rig.focus.hasFocus, isTrue);
    expect(tester.testTextInput.isVisible, isTrue);
    expect(find.byType(ImagePager), findsNothing);
  });
}
