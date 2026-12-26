"""Synthetic self-checks of the evidence gate, not actual Flutter tests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from check_results import RELATED, TARGET, verify


def fixture(mode):
    records = [{'type': 'start'}]
    for i, (name, expected) in enumerate(TARGET.items(), start=1):
        records.append({'type': 'testStart', 'test': {'id': i, 'name': name}})
        failed = mode == 'base' and expected is not None
        if failed:
            records.append({'type': 'print', 'testID': i, 'message': f'Expected: finder Actual: zero {expected}'})
        records.append({'type': 'testDone', 'testID': i, 'hidden': False, 'skipped': False,
                        'result': 'error' if failed else 'success'})
    records.append({'type': 'done', 'success': mode != 'base'})
    return records


def related_fixture():
    """Six announced suites, realistic hidden loads, groups and outcomes."""
    records = [{'type': 'start'}]
    for index, path in enumerate(RELATED, 1):
        suite = index * 10
        records.extend([
            {'type': 'suite', 'suite': {'id': suite, 'path': path, 'platform': 'vm'}},
            {'type': 'testStart', 'test': {'id': suite + 1, 'suiteID': suite, 'name': f'loading {path}', 'groupIDs': []}},
        ])
    records.append({'type': 'allSuites', 'count': len(RELATED)})
    for index, _ in enumerate(RELATED, 1):
        suite = index * 10
        records.extend([
            {'type': 'testDone', 'testID': suite + 1, 'hidden': True, 'skipped': False, 'result': 'success'},
            {'type': 'group', 'group': {'id': suite + 2, 'suiteID': suite, 'parentID': None, 'name': '', 'testCount': 2}},
        ])
        for number, skipped in ((3, False), (4, True)):
            records.extend([
                {'type': 'testStart', 'test': {'id': suite + number, 'suiteID': suite, 'name': f'test {suite + number}', 'groupIDs': [suite + 2]}},
                {'type': 'testDone', 'testID': suite + number, 'hidden': False, 'skipped': skipped, 'result': 'success'},
            ])
    records.append({'type': 'done', 'success': True})
    return records


def without_suites(records, remove):
    test_ids = {e['test']['id'] for e in records
                if e['type'] == 'testStart' and e['test']['suiteID'] in remove}
    filtered = []
    for event in records:
        kind = event['type']
        if kind == 'suite' and event['suite']['id'] in remove:
            continue
        if kind == 'testStart' and event['test']['id'] in test_ids:
            continue
        if kind in ('testDone', 'print', 'error') and event.get('testID') in test_ids:
            continue
        if kind == 'group' and event['group']['suiteID'] in remove:
            continue
        if kind == 'allSuites':
            event = {**event, 'count': event['count'] - len(remove)}
        filtered.append(event)
    return filtered


class EvidenceGate(unittest.TestCase):
    def check(self, records, mode, status):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'result.jsonl'
            path.write_text('\n'.join(json.dumps(r) for r in records))
            return verify(path, mode, status, app_root=Path(tmp))

    def test_expected_pair(self):
        self.assertEqual(self.check(fixture('base'), 'base', 1)['passed'], 4)
        self.assertEqual(self.check(fixture('candidate'), 'candidate', 0)['passed'], 8)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            self.check(fixture('candidate')[:-1], 'candidate', 0)

    def test_false_green(self):
        with self.assertRaises(ValueError):
            self.check(fixture('candidate'), 'base', 0)

    def test_unrelated_failure(self):
        events = fixture('base')
        msg = next(x for x in events if x['type'] == 'print')
        msg['message'] = 'unrelated runtime error, no finder check'
        with self.assertRaises(ValueError):
            self.check(events, 'base', 1)

    def test_missing_result(self):
        events = fixture('candidate')
        events = [e for e in events if not (e.get('type') == 'testDone' and e.get('testID') == 1)]
        with self.assertRaises(ValueError):
            self.check(events, 'candidate', 0)

    def test_skip(self):
        events = fixture('candidate')
        next(e for e in events if e['type'] == 'testDone')['skipped'] = True
        with self.assertRaises(ValueError):
            self.check(events, 'candidate', 0)

    def test_wrong_fixture(self):
        events = fixture('candidate')
        next(e for e in events if e['type'] == 'testStart')['test']['name'] = 'invented'
        with self.assertRaises(ValueError):
            self.check(events, 'candidate', 0)

    def test_wrong_exit(self):
        with self.assertRaises(ValueError):
            self.check(fixture('candidate'), 'candidate', 1)

    def test_duplicate(self):
        events = fixture('candidate')
        idx = next(i for i, e in enumerate(events) if e['type'] == 'testDone')
        events.insert(idx, events[idx].copy())
        with self.assertRaises(ValueError):
            self.check(events, 'candidate', 0)

    def test_signal_not_an_assertion_status(self):
        with self.assertRaises(ValueError):
            self.check(fixture('base'), 'base', 137)

    def test_hidden_suite_failure(self):
        events = fixture('base')
        events[-1:-1] = [
            {'type': 'testStart', 'test': {'id': 91, 'name': 'loading'}},
            {'type': 'testDone', 'testID': 91, 'hidden': True, 'skipped': False, 'result': 'error'},
        ]
        with self.assertRaises(ValueError):
            self.check(events, 'base', 1)

    def test_related_complete_six(self):
        result = self.check(related_fixture(), 'related', 0)
        self.assertEqual(result['visible'], 12)
        self.assertEqual(result['passed'], 6)
        self.assertEqual(result['skipped'], 6)
        self.assertEqual({row['suite_path'] for row in result['related_suites']}, set(RELATED))
        self.assertTrue(all(row['visible'] == row['declared_tests'] == 2 for row in result['related_suites']))

    def test_related_normalized_paths_inside_app(self):
        records = related_fixture()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            suites = [e['suite'] for e in records if e['type'] == 'suite']
            suites[0]['path'] = './' + RELATED[0]
            suites[1]['path'] = str(root / RELATED[1])
            path = root / 'result.jsonl'
            path.write_text('\n'.join(json.dumps(e) for e in records))
            result = verify(path, 'related', 0, app_root=root)
            self.assertEqual(len(result['related_suites']), 6)

    def test_related_single_suite_false_green(self):
        events = without_suites(related_fixture(), {20, 30, 40, 50, 60})
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)
        with self.assertRaises(ValueError):
            self.check(fixture('candidate'), 'related', 0)

    def test_related_omitted_suite(self):
        with self.assertRaises(ValueError):
            self.check(without_suites(related_fixture(), {60}), 'related', 0)

    def test_related_replaced_suite(self):
        events = related_fixture()
        next(e for e in events if e['type'] == 'suite')['suite']['path'] = 'test/bots/unrelated_test.dart'
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_duplicate_normalized_path(self):
        events = related_fixture()
        suites = [e['suite'] for e in events if e['type'] == 'suite']
        suites[1]['path'] = './' + suites[0]['path']
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_duplicate_suite_id(self):
        events = related_fixture()
        suites = [e['suite'] for e in events if e['type'] == 'suite']
        suites[1]['id'] = suites[0]['id']
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_duplicate_all_suites(self):
        events = related_fixture()
        i = next(i for i, e in enumerate(events) if e['type'] == 'allSuites')
        events.insert(i, events[i].copy())
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_invalid_all_suites_count(self):
        events = related_fixture()
        next(e for e in events if e['type'] == 'allSuites')['count'] = 5
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_missing_all_suites(self):
        events = [e for e in related_fixture() if e['type'] != 'allSuites']
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_single_suite_all_skipped(self):
        events = related_fixture()
        for event in events:
            if event['type'] == 'testDone' and event['testID'] in (13, 14):
                event['skipped'] = True
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_hidden_only_suite(self):
        events = [e for e in related_fixture() if not (
            (e['type'] == 'testStart' and e['test']['id'] in (13, 14))
            or (e['type'] == 'testDone' and e['testID'] in (13, 14))
        )]
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_hidden_suite_error(self):
        events = related_fixture()
        next(e for e in events if e['type'] == 'testDone' and e['testID'] == 11)['result'] = 'error'
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_undeclared_suite_id(self):
        events = related_fixture()
        next(e for e in events if e['type'] == 'testStart' and e['test']['id'] == 13)['test']['suiteID'] = 999
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_missing_test_end(self):
        events = [e for e in related_fixture() if not (e['type'] == 'testDone' and e['testID'] == 13)]
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_incomplete_root_group_count(self):
        events = [e for e in related_fixture() if not (
            (e['type'] == 'testStart' and e['test']['id'] == 14)
            or (e['type'] == 'testDone' and e['testID'] == 14)
        )]
        # Every suite still has a passed test: root count must catch this.
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_missing_root_group(self):
        events = [e for e in related_fixture() if not (e['type'] == 'group' and e['group']['suiteID'] == 10)]
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_wrong_root_group_membership(self):
        events = related_fixture()
        next(e for e in events if e['type'] == 'testStart' and e['test']['id'] == 13)['test']['groupIDs'] = [22]
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_outside_checkout_suffix(self):
        events = related_fixture()
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / 'app'
            root.mkdir()
            next(e for e in events if e['type'] == 'suite')['suite']['path'] = str(Path(tmp) / 'other' / RELATED[0])
            path = Path(tmp) / 'result.jsonl'
            path.write_text('\n'.join(json.dumps(e) for e in events))
            with self.assertRaises(ValueError):
                verify(path, 'related', 0, app_root=root)

    def test_related_error_event_despite_success_result(self):
        events = related_fixture()
        events.insert(-1, {'type': 'error', 'testID': 13, 'error': 'unexpected test error'})
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)

    def test_related_abnormal_exit_or_terminal(self):
        with self.assertRaises(ValueError):
            self.check(related_fixture(), 'related', 137)
        with self.assertRaises(ValueError):
            self.check(related_fixture()[:-1], 'related', 0)
        events = related_fixture()
        events[-1]['success'] = False
        with self.assertRaises(ValueError):
            self.check(events, 'related', 0)


if __name__ == '__main__':
    unittest.main()
