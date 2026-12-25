// Synthetic, offline reproduction of the native Tavern inspection growth and
// its message-tree read cost. No personal/database backup input is accepted.
// Run from packages/dsh_tavern: dart run tool/repro_issue_4223_tree.dart
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:dsh_tavern/dsh_tavern.dart';
import 'package:sqlite3/sqlite3.dart';

import '../test/support/t24_engine_harness.dart';

String hash(Object? data) => sha256.convert(utf8.encode(jsonEncode(data))).toString();
void verify(bool ok, String label) {
  if (!ok) throw StateError(label);
}

List<Object?> usageFields(TavernPathUsage u) => [
  u.model,
  u.utcWeekday,
  u.utcHour,
  u.promptTokens,
  u.cacheHitTokens,
  u.completionTokens,
  u.replyCount,
];

List<Object?> fields(TavernTreeNode n) => [
  n.nodeId,
  n.parentId,
  n.role.name,
  n.speaker,
  n.preview,
  n.at.toIso8601String(),
  n.isCurrentPath,
  n.siblingIndex,
  n.siblingCount,
  n.hidden,
  n.branchName,
  n.speakerCharacterId,
];

Future<void> main() async {
  final h = await T24Harness.open();
  try {
    const turnCount = 12;
    final description = List.generate(
      7000,
      (i) => 'Synthetic fictional card description section ${i.toString().padLeft(5, '0')}. No real data.\n',
    ).join();
    await h.engine.setPreset(ChatPreset({...t24Preset().raw, 'openai_max_context': 1000000, 'openai_max_tokens': 256}));
    await h.engine.updateCharacterFields(h.characterId, {'description': description});
    final replies = <TavernMessage>[];
    for (var i = 0; i < turnCount; i++) {
      replies.add(
        await h.reply(
          'Synthetic reply $i 😀\u0000尾',
          usage: TavernUsage(
            promptTokens: 1000 + i,
            cacheHitTokens: 800 + i,
            completionTokens: i + 1,
            model: 'fixture-model',
          ),
        ),
      );
    }
    await h.engine.nameBranch(h.chatId, replies[2].nodeId, '历史分支 😀');
    await h.engine.setHidden(h.chatId, replies[3].nodeId, true);
    await h.reopen(); // close and reopen a real on-disk SQLite database
    final file = File('${h.root.path}/tavern.sqlite3');
    final db = sqlite3.open(file.path, mode: OpenMode.readOnly);
    try {
      final databaseFacts = db.select('PRAGMA page_count').single.values.single;
      final raw = db.select(
        'SELECT id, parent_id, extra, original, reported_usage FROM nodes WHERE chat_id=? ORDER BY seq',
        [h.chatId],
      );
      final snapshots = <String, String>{};
      final bodies = <String>{};
      final bytes = <int>[];
      for (final row in raw) {
        final extra = jsonDecode(row['extra'] as String) as Map<String, Object?>;
        final own = extra['dshgo'];
        final inspection = own is Map<String, Object?> ? own['inspection'] : null;
        if (inspection is! Map<String, Object?>) continue;
        final nodeId = row['id'] as String;
        verify(inspection['nodeId'] == nodeId && inspection['chatId'] == h.chatId, 'snapshot identity');
        snapshots[nodeId] = hash(inspection);
        final prompt = inspection['prompt']! as Map<String, Object?>;
        bodies.add(hash(prompt['body']));
        bytes.add(utf8.encode(row['extra'] as String).length);
      }
      // The stored prompt is the actual captured request, not from current variables.
      verify(
        snapshots.length == turnCount && snapshots.values.toSet().length == turnCount,
        'distinct historic evidence',
      );
      verify(bodies.length == turnCount, 'distinct generation requests');
      for (final reply in replies) {
        final preserved = await h.engine.inspectTurn(h.chatId, nodeId: reply.nodeId);
        verify(preserved != null && hash(preserved.toJson()) == snapshots[reply.nodeId], 'history read round trip');
      }
      final leaf = (await h.engine.path(h.chatId, limit: 1000)).last.nodeId;
      final usageBefore = (await h.engine.pathUsage(h.chatId)).map(usageFields).toList();
      final store = ChatStore.open(file.path);
      List<List<Object?>> expected;
      try {
        final nodes = store.allNodes(h.chatId);
        final onPath = <String>{};
        String? next = leaf;
        final byId = {for (final n in nodes) n.message.nodeId: n};
        while (next != null) {
          verify(onPath.add(next), 'acyclic');
          next = byId[next]!.message.parentId;
        }
        expected = [
          for (final n in nodes)
            [
              n.message.nodeId,
              n.message.parentId,
              n.message.role.name,
              n.message.speaker,
              String.fromCharCodes(n.message.text.runes.take(64)),
              n.message.at.toIso8601String(),
              onPath.contains(n.message.nodeId),
              n.message.siblingIndex,
              n.message.siblingCount,
              n.message.hidden,
              (n.extra['dshgo'] is Map<String, Object?> &&
                      (n.extra['dshgo']! as Map<String, Object?>)['branchName'] is String)
                  ? (n.extra['dshgo']! as Map<String, Object?>)['branchName']
                  : null,
              n.message.speakerCharacterId,
            ],
        ];
      } finally {
        await store.close();
      }
      final watch = Stopwatch();
      final samples = <int>[];
      for (var i = 0; i < 9; i++) {
        watch.reset();
        watch.start();
        final tree = await h.engine.tree(h.chatId);
        watch.stop();
        verify(jsonEncode(tree.map(fields).toList()) == jsonEncode(expected), 'tree field parity');
        if (i >= 2) samples.add(watch.elapsedMicroseconds);
      }
      verify(
        jsonEncode(raw.map((r) => r.values.toList()).toList()) ==
            jsonEncode(
              db
                  .select(
                    'SELECT id, parent_id, extra, original, reported_usage FROM nodes WHERE chat_id=? ORDER BY seq',
                    [h.chatId],
                  )
                  .map((r) => r.values.toList())
                  .toList(),
            ),
        'tree does not mutate physical data',
      );
      verify(
        jsonEncode((await h.engine.pathUsage(h.chatId)).map(usageFields).toList()) == jsonEncode(usageBefore),
        'usage unchanged',
      );
      samples.sort();
      print(
        jsonEncode({
          'turns': turnCount,
          'description_utf8': utf8.encode(description).length,
          'nodes': raw.length,
          'distinct_inspections': snapshots.values.toSet().length,
          'distinct_request_bodies': bodies.length,
          'inspection_node_extra_bytes': bytes,
          'inspection_node_extra_total': bytes.reduce((a, b) => a + b),
          'db_bytes_after_reopen': file.lengthSync(),
          'db_pages': databaseFacts,
          'tree_samples_us_sorted': samples,
          'tree_median_us': samples[samples.length ~/ 2],
          'tree_nodes': expected.length,
          'exact_fields_compared': 12,
          'physical_rows_unchanged': true,
          'peak_rss_bytes': ProcessInfo.maxRss,
        }),
      );
    } finally {
      db.close();
    }
  } finally {
    await h.dispose();
  }
}
