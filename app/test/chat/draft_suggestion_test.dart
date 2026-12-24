import 'package:dsh_app/ui/chat/draft_suggestion.dart';
import 'package:dsh_app/ui/chat/mention/mention_text_controller.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart' show TextEditingController;
import 'package:flutter_test/flutter_test.dart';

TextEditingValue _append(TextEditingValue draft, String suggestion) {
  final controller = TextEditingController.fromValue(draft);
  applyDraftSuggestion(controller, suggestion);
  final result = controller.value;
  controller.dispose();
  return result;
}

void main() {
  test('an empty draft gets the original suggestion with the caret at its end', () {
    final result = _append(TextEditingValue.empty, '开头🙂');
    expect(result.text, '开头🙂');
    expect(result.selection, TextSelection.collapsed(offset: result.text.length));
  });

  test('empty suggestions and the same final suggestion do not change the editing value', () {
    const draft = TextEditingValue(text: '甲\n\n乙', selection: TextSelection(baseOffset: 0, extentOffset: 1));
    expect(_append(draft, ''), same(draft));
    expect(_append(draft, '乙'), same(draft));
    const only = TextEditingValue(text: '乙', selection: TextSelection.collapsed(offset: 0));
    expect(_append(only, '乙'), same(only));
  });

  test('appending cannot erase any existing text, even when the whole draft is selected', () {
    for (final original in ['草稿', '  ', '🙂e\u0301\n', '@lib/a.dart ', '甲\n\n', '甲\r\n乙']) {
      final selections = [
        const TextSelection.collapsed(offset: -1),
        TextSelection(baseOffset: 0, extentOffset: original.length),
        TextSelection(baseOffset: original.length, extentOffset: 0),
      ];
      for (final selection in selections) {
        final draft = TextEditingValue(text: original, selection: selection);
        final result = _append(draft, '建议🙂');
        expect(result.text.startsWith(original), isTrue);
        expect(result.text.endsWith('\n\n建议🙂'), isTrue);
        expect(result.selection, TextSelection.collapsed(offset: result.text.length));
        expect(_append(result, '建议🙂'), same(result));
      }
    }
  });

  test('a suggestion keeps the characters of an unfinished composition', () {
    const draft = TextEditingValue(
      text: '之前ni',
      selection: TextSelection.collapsed(offset: 4),
      composing: TextRange(start: 2, end: 4),
    );
    final result = _append(draft, '你好');
    expect(result.text, '之前ni\n\n你好');
    expect(result.composing, TextRange.empty);
  });

  test('appending through the mention controller preserves a picked extensionless chip and text', () {
    final controller = MentionTextController();
    addTearDown(controller.dispose);
    controller.insertMention('@LICENSE', start: 0, end: 0);
    expect(controller.tokens, hasLength(1));
    final chip = controller.tokens.single;
    final original = controller.text;
    controller.selection = TextSelection(baseOffset: 0, extentOffset: original.length);
    applyDraftSuggestion(controller, '看看这个文件');
    expect(controller.text, '$original\n\n看看这个文件');
    expect(controller.tokens, [chip], reason: 'do not reparse a picked chip as if the user replaced a selection');
  });

  test('a different suggestion can be added to the same draft without replacing it', () {
    final first = _append(TextEditingValue.empty, '甲');
    expect(_append(first, '乙').text, '甲\n\n乙');
  });
}
