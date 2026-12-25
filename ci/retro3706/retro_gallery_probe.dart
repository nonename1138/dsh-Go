// Test-only entrypoint. No DSH engine, account, model, native grants or session setup.
import 'dart:ui' as ui;

import 'package:dsh_app/state/attachments.dart';
import 'package:dsh_app/ui/forum/forum_composer_sheet.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const MaterialApp(home: _Probe()));
}

class _Probe extends StatefulWidget {
  const _Probe();
  @override
  State<_Probe> createState() => _ProbeState();
}

class _ProbeState extends State<_Probe> {
  final _picker = const DeviceAttachmentPicker();
  final _container = ProviderContainer();
  bool _busy = false;
  String _status = 'RETRO_READY';

  Future<String> _color(DraftAttachment attachment) async {
    if (!attachment.isImage || attachment.bytes.isEmpty) return 'invalid';
    final codec = await ui.instantiateImageCodec(attachment.bytes);
    try {
      final frame = await codec.getNextFrame();
      try {
        final image = frame.image;
        final bytes = await image.toByteData(
          format: ui.ImageByteFormat.rawRgba,
        );
        if (bytes == null) return 'invalid';
        final offset =
            ((image.height ~/ 2) * image.width + image.width ~/ 2) * 4;
        final r = bytes.getUint8(offset);
        final g = bytes.getUint8(offset + 1);
        final b = bytes.getUint8(offset + 2);
        if (r > 200 && g < 50 && b < 50) return 'red';
        if (b > 200 && g < 50 && r < 50) return 'blue';
        return 'other';
      } finally {
        frame.image.dispose();
      }
    } finally {
      codec.dispose();
    }
  }

  Future<void> _run(String name) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _status = 'Waiting';
    });
    // Fixed markers contain neither paths nor file names nor any user data.
    debugPrint('RETRO_PICKER|$name|start');
    String result;
    try {
      if (name == 'forum') {
        final selected = await _container.read(forumImagePickerProvider)();
        result = 'count=${selected == null ? 0 : 1}|colors=none';
      } else {
        final resultList = await _picker.pickImages(
          limit: name == 'multi' ? 9 : 1,
        );
        final colors = await Future.wait(resultList.map(_color));
        result =
            'count=${resultList.length}|colors=${colors.isEmpty ? "none" : colors.join(",")}';
      }
    } catch (_) {
      result = 'error';
    }
    debugPrint('RETRO_PICKER|$name|result|$result');
    if (!mounted) return;
    setState(() {
      _busy = false;
      _status = result;
    });
  }

  Widget _button(String name, String label) => Semantics(
    label: label,
    button: true,
    excludeSemantics: true,
    child: FilledButton(
      onPressed: _busy ? null : () => _run(name),
      child: Text(label),
    ),
  );

  @override
  void dispose() {
    _container.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('DSHGo synthetic gallery probe')),
    body: Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          _button('multi', 'RETRO_MULTI'),
          _button('one', 'RETRO_ONE'),
          _button('forum', 'RETRO_FORUM'),
          Text(_status),
        ],
      ),
    ),
  );
}
