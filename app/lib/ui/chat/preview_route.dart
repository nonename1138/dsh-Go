import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart' show TickerFuture;

/// A preview is a reading surface. Its pop must not restore the composer's
/// hidden keyboard via the previous route's remembered focused child.
/// Do this when the route is presented, never when its object is constructed.
mixin _ReleasePreviewFocus<T> on PageRoute<T> {
  void _releasePreviousFocus() {
    if (!isCurrent || !requestFocus) return;
    final focus = FocusManager.instance.primaryFocus;
    final presentingNavigator = navigator?.focusNode;
    if (focus == null || presentingNavigator == null || !focus.ancestors.contains(presentingNavigator)) return;
    // Only the actual editable-text node can resurrect an on-screen keyboard.
    // Keep the route's normal restoration of a button or other keyboard target.
    final editor = focus.context?.findAncestorStateOfType<EditableTextState>();
    if (editor?.widget.focusNode == focus) focus.unfocus();
  }

  @override
  TickerFuture didPush() {
    _releasePreviousFocus();
    return super.didPush();
  }

  @override
  void didAdd() {
    _releasePreviousFocus();
    super.didAdd();
  }
}

/// Preserve each viewer's existing material or explicit fade transition;
/// the focus lifecycle is shared by both rather than every caller guessing.
class PreviewMaterialPageRoute<T> extends MaterialPageRoute<T> with _ReleasePreviewFocus<T> {
  PreviewMaterialPageRoute({required super.builder});
}

class PreviewPageRouteBuilder<T> extends PageRouteBuilder<T> with _ReleasePreviewFocus<T> {
  PreviewPageRouteBuilder({
    required super.pageBuilder,
    super.opaque,
    super.barrierColor,
    super.transitionDuration,
    super.reverseTransitionDuration,
  });
}
