// Synthetic, offline reproduction of the native Tavern inspection growth and
// its message-tree read cost. No personal/database backup input is accepted.
// Android test-only adaptation of the exact public 25-node reproduction.
// Workload, per-sample 12-field comparison and physical-row/usage checks preserved.
import 'dart:convert';
import 'dart:io';
import 'dart:ffi' as ffi;

import 'package:crypto/crypto.dart';
import 'package:dsh_tavern/dsh_tavern.dart';
import 'package:ffi/ffi.dart';
// The locked package's actual FFI symbol address is needed for test-only dladdr provenance.
// ignore: implementation_imports
import 'package:sqlite3/src/ffi/libsqlite3.g.dart' as sqlite_symbols;
import 'package:sqlite3/sqlite3.dart';

import 't24_engine_harness.dart';

String hash(Object? data) =>
    sha256.convert(utf8.encode(jsonEncode(data))).toString();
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

// Read only the loaded native symbol's provenance in this process. No private
// app path is emitted; only library basename and whether the installed APK
// supplied it. No alternate SQLite library is ever opened or substituted.
final class _DlInfo extends ffi.Struct {
  external ffi.Pointer<Utf8> filename;
  external ffi.Pointer<ffi.Void> base;
  external ffi.Pointer<Utf8> symbol;
  external ffi.Pointer<ffi.Void> symbolAddress;
}

Map<String, Object?> nativeIdentity(Database db) {
  verify(Platform.isAndroid, 'Actual Android app process required');
  verify(
    ffi.Abi.current() == ffi.Abi.androidX64,
    'Actual Android x86_64 ABI required',
  );
  final result = db.select(
    'SELECT sqlite_version() AS v, sqlite_source_id() AS s, json_valid(?) AS j',
    ['{"synthetic":1}'],
  ).single;
  final options = db
      .select('PRAGMA compile_options')
      .map((row) => row.values.single)
      .toList();
  verify(
    result['j'] == 1 && result['v'] == '3.54.1',
    'Unexpected locked SQLite runtime or JSON1',
  );
  final info = calloc<_DlInfo>();
  try {
    final dladdr = ffi.DynamicLibrary.open('libdl.so')
        .lookupFunction<
          ffi.Int Function(ffi.Pointer<ffi.Void>, ffi.Pointer<_DlInfo>),
          int Function(ffi.Pointer<ffi.Void>, ffi.Pointer<_DlInfo>)
        >('dladdr');
    final address = sqlite_symbols.addresses.sqlite3_libversion
        .cast<ffi.Void>();
    verify(
      dladdr(address, info) != 0 && info.ref.filename != ffi.nullptr,
      'SQLite native symbol provenance unavailable',
    );
    final path = info.ref.filename.toDartString();
    final name = path.split('/').last;
    verify(
      name.startsWith('libsqlite3') && name.endsWith('.so'),
      'Unexpected loaded SQLite library',
    );
    final appPackageDirectory = path
        .split('/')
        .any(
          (component) => component.startsWith('io.github.ccch1mneyyy.dsh_app-'),
        );
    verify(
      appPackageDirectory,
      'Loaded SQLite native library is not in this exact installed package',
    );
    final apkLocation =
        path.contains('/data/app/') && path.contains('!/lib/x86_64/')
        ? 'apk_direct'
        : path.contains('/data/app/') && path.contains('/lib/x86_64/')
        ? 'apk_extracted'
        : 'unverified';
    verify(
      apkLocation != 'unverified',
      'SQLite loaded library not proven to belong to installed app APK',
    );
    return {
      'platform': Platform.operatingSystem,
      'abi': ffi.Abi.current().toString(),
      'sqlite_version': result['v'],
      'sqlite_source_id': result['s'],
      'sqlite_compile_options_sha256': hash(options),
      'sqlite_json1_verified': true,
      'sqlite_loaded_name': name,
      'sqlite_loaded_location': apkLocation,
      'sqlite_loaded_own_package': true,
    };
  } finally {
    calloc.free(info);
  }
}

// IDs are intentionally fresh random identifiers in the unmodified store.
// Compare all literal fields within each run; normalize only identity fields
// across runs so unrelated generated UUIDs don't masquerade as data drift.
String logicalTreeHash(List<List<Object?>> tree, String characterId) {
  final ids = <String, int>{
    for (var i = 0; i < tree.length; i++) tree[i][0] as String: i,
  };
  verify(ids.length == tree.length, 'duplicate node identity');
  final normalized = [
    for (final row in tree)
      [
        ids[row[0]],
        if (row[1] == null)
          null
        else
          ids[row[1]] ?? (throw StateError('unresolved parent')),
        ...row.sublist(2, 11),
        if (row[11] == null)
          null
        else
          row[11] == characterId
              ? 'fixture-character'
              : (throw StateError('unexpected speaker identity')),
      ],
  ];
  return hash(normalized);
}

Future<Map<String, Object?>> runBenchmark() async {
  verify(Platform.isAndroid, 'Actual Android execution required');
  final h = await T24Harness.open();
  late Map<String, Object?> report;
  try {
    const turnCount = 12;
    final description = List.generate(
      7000,
      (i) =>
          'Synthetic fictional card description section ${i.toString().padLeft(5, '0')}. No real data.\n',
    ).join();
    await h.engine.setPreset(
      ChatPreset({
        ...t24Preset().raw,
        'openai_max_context': 1000000,
        'openai_max_tokens': 256,
      }),
    );
    await h.engine.updateCharacterFields(h.characterId, {
      'description': description,
    });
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
      final native = nativeIdentity(db);
      final databaseFacts = db.select('PRAGMA page_count').single.values.single;
      final pageSize = db.select('PRAGMA page_size').single.values.single;
      final fileSizeBefore = file.lengthSync();
      final raw = db.select(
        'SELECT id, parent_id, extra, original, reported_usage FROM nodes WHERE chat_id=? ORDER BY seq',
        [h.chatId],
      );
      final snapshots = <String, String>{};
      final bodies = <String>{};
      final bytes = <int>[];
      for (final row in raw) {
        final extra =
            jsonDecode(row['extra'] as String) as Map<String, Object?>;
        final own = extra['dshgo'];
        final inspection = own is Map<String, Object?>
            ? own['inspection']
            : null;
        if (inspection is! Map<String, Object?>) continue;
        final nodeId = row['id'] as String;
        verify(
          inspection['nodeId'] == nodeId && inspection['chatId'] == h.chatId,
          'snapshot identity',
        );
        snapshots[nodeId] = hash(inspection);
        final prompt = inspection['prompt']! as Map<String, Object?>;
        bodies.add(hash(prompt['body']));
        bytes.add(utf8.encode(row['extra'] as String).length);
      }
      // The stored prompt is the actual captured request, not from current variables.
      verify(
        snapshots.length == turnCount &&
            snapshots.values.toSet().length == turnCount,
        'distinct historic evidence',
      );
      verify(bodies.length == turnCount, 'distinct generation requests');
      for (final reply in replies) {
        final preserved = await h.engine.inspectTurn(
          h.chatId,
          nodeId: reply.nodeId,
        );
        verify(
          preserved != null &&
              hash(preserved.toJson()) == snapshots[reply.nodeId],
          'history read round trip',
        );
      }
      final leaf = (await h.engine.path(h.chatId, limit: 1000)).last.nodeId;
      final usageBefore = (await h.engine.pathUsage(h.chatId))
          .map(usageFields)
          .toList();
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
                      (n.extra['dshgo']! as Map<String, Object?>)['branchName']
                          is String)
                  ? (n.extra['dshgo']! as Map<String, Object?>)['branchName']
                  : null,
              n.message.speakerCharacterId,
            ],
        ];
      } finally {
        await store.close();
      }
      verify(
        raw.length == 25 && expected.length == 25,
        'exact 25-node synthetic tree',
      );
      verify(
        h.model.generated == turnCount,
        'exact synthetic model event count',
      );
      final rawValues = raw.map((r) => r.values.toList()).toList();
      final rawBeforeSha = hash(rawValues);
      final usageBeforeSha = hash(usageBefore);
      final expectedSha = hash(expected);
      final normalizedSha = logicalTreeHash(expected, h.characterId);
      final watch = Stopwatch();
      final samples = <int>[];
      final allTreeHashes = <String>[];
      for (var i = 0; i < 9; i++) {
        watch.reset();
        watch.start();
        final tree = await h.engine.tree(h.chatId);
        watch.stop();
        final observed = tree.map(fields).toList();
        verify(
          jsonEncode(observed) == jsonEncode(expected),
          'tree field parity',
        );
        final observedHash = hash(observed);
        verify(observedHash == expectedSha, 'tree field hash parity');
        allTreeHashes.add(observedHash);
        if (i >= 2) samples.add(watch.elapsedMicroseconds);
      }
      final afterRows = db
          .select(
            'SELECT id, parent_id, extra, original, reported_usage FROM nodes WHERE chat_id=? ORDER BY seq',
            [h.chatId],
          )
          .map((r) => r.values.toList())
          .toList();
      final usageAfter = (await h.engine.pathUsage(h.chatId))
          .map(usageFields)
          .toList();
      verify(
        jsonEncode(rawValues) == jsonEncode(afterRows),
        'tree does not mutate physical data',
      );
      verify(rawBeforeSha == hash(afterRows), 'physical row SHA unchanged');
      verify(
        jsonEncode(usageAfter) == jsonEncode(usageBefore),
        'usage unchanged',
      );
      verify(usageBeforeSha == hash(usageAfter), 'usage SHA unchanged');
      final fileSizeAfter = file.lengthSync();
      final pagesAfter = db.select('PRAGMA page_count').single.values.single;
      verify(
        fileSizeBefore == fileSizeAfter && databaseFacts == pagesAfter,
        'branch reads do not resize fixture DB',
      );
      verify(
        samples.length == 7 && samples.every((sample) => sample > 0),
        'incomplete timing samples',
      );
      final sorted = [...samples]..sort();
      report = {
        ...native,
        'turns': turnCount,
        'description_utf8': utf8.encode(description).length,
        'nodes': raw.length,
        'distinct_inspections': snapshots.values.toSet().length,
        'distinct_request_bodies': bodies.length,
        'historic_round_trips': replies.length,
        'inspection_node_extra_bytes': bytes,
        'inspection_node_extra_total': bytes.reduce((a, b) => a + b),
        'db_bytes_before': fileSizeBefore,
        'db_bytes_after': fileSizeAfter,
        'db_pages_before': databaseFacts,
        'db_pages_after': pagesAfter,
        'db_page_size': pageSize,
        'warmups': 2,
        'tree_samples_us': samples,
        'tree_median_us': sorted[sorted.length ~/ 2],
        'tree_nodes': expected.length,
        'exact_fields_compared': 12,
        'tree_checks': allTreeHashes.length,
        'tree_expected_sha256': expectedSha,
        'all_tree_sample_hashes_match': allTreeHashes.every(
          (value) => value == expectedSha,
        ),
        'logical_tree_sha256': normalizedSha,
        'physical_before_sha256': rawBeforeSha,
        'physical_after_sha256': hash(afterRows),
        'physical_rows_unchanged': true,
        'usage_before_sha256': usageBeforeSha,
        'usage_after_sha256': hash(usageAfter),
        'usage_unchanged': true,
        'model_events_only': true,
        'model_calls': h.model.generated,
        'debug_emulator_timing_only': true,
      };
    } finally {
      db.close();
    }
  } finally {
    await h.dispose();
  }
  verify(!await h.root.exists(), 'synthetic fixture not disposed');
  report['synthetic_fixture_deleted'] = true;
  return report;
}
