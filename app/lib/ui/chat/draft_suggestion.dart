import 'package:flutter/widgets.dart' show TextEditingController, TextEditingValue, TextSelection;

import 'mention/mention_text_controller.dart';

/// A suggestion offers text to edit, not a command to replace or send a draft.
/// Keep every code unit of the existing text, including selected text and an
/// unfinished IME composition. A repeated tap on the final suggestion is harmless.
void applyDraftSuggestion(TextEditingController controller, String suggestion) {
  final before = controller.text;
  if (suggestion.isEmpty || before == suggestion || before.endsWith('\n\n$suggestion')) return;
  final gap = before.isEmpty || before.endsWith('\n\n')
      ? ''
      : before.endsWith('\n')
      ? '\n'
      : '\n\n';
  final suffix = '$gap$suggestion';
  // Tell the mention editor the exact insertion: a picked chip such as
  // @LICENSE must not be reparsed as a replacement of the selected range.
  if (controller is MentionTextController) {
    controller.appendDraftText(suffix);
    return;
  }
  final text = before + suffix;
  controller.value = TextEditingValue(
    text: text,
    selection: TextSelection.collapsed(offset: text.length),
  );
}
