"""Fail closed if actual Flutter JSON results are missing or not a paired regression."""
import argparse
import json
from pathlib import Path

TARGET = {
    'a native history table draws its data and has no answer or dismiss action': None,
    'a closed interactive blueprint cannot submit again; a pending stub is not drawn twice': None,
    'numeric historical cells preserve their Dart values instead of rounding': '0.001',
    'exact native text boundaries still render without a web fallback': None,
    'a long cell uses the existing web fallback rather than losing data': 'TextButton',
    'a long label uses the existing web fallback rather than losing data': 'TextButton',
    'a caption uses the existing web fallback rather than losing data': 'TextButton',
    'empty tables retain the current noninteractive empty state': None,
}


RELATED = (
    'test/bots/bot_view_choice_test.dart',
    'test/bots/bot_view_submit_test.dart',
    'test/bots/bot_view_visible_inputs_test.dart',
    'test/bots/bots_pagination_race_test.dart',
    'test/bots/bots_room_poll_recovery_test.dart',
    'test/chat/dsh_ui/dsh_ui_model_test.dart',
)


def _nonnegative_int(value):
    return type(value) is int and value >= 0


def _suite_path(raw, app_root: Path):
    if not isinstance(raw, str) or not raw or '\x00' in raw:
        raise ValueError('missing or invalid suite path')
    source = Path(raw)
    if not source.is_absolute():
        source = app_root / source
    try:
        # The actual invocation runs from the candidate app directory. Accept
        # relative or absolute paths only if they normalize inside that root;
        # a coincidentally matching suffix in another checkout is not evidence.
        return source.resolve().relative_to(app_root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f'suite path outside the candidate app: {raw}') from exc


def _verify_related(events, starts, ends, messages, app_root: Path):
    suite_events = {}
    root_groups = {}
    group_ids = set()
    announced_counts = []
    for event in events:
        kind = event.get('type')
        if kind == 'suite':
            suite = event['suite']
            suite_id = suite.get('id')
            if not _nonnegative_int(suite_id) or suite_id in suite_events:
                raise ValueError('invalid or duplicate suite ID')
            normalized = _suite_path(suite.get('path'), app_root)
            if normalized in suite_events.values():
                raise ValueError(f'duplicate suite path: {normalized}')
            if normalized not in RELATED:
                raise ValueError(f'unexpected related suite: {normalized}')
            suite_events[suite_id] = normalized
        elif kind == 'allSuites':
            announced_counts.append(event.get('count'))
        elif kind == 'testStart':
            suite_id = event['test'].get('suiteID')
            if not _nonnegative_int(suite_id) or suite_id not in suite_events:
                raise ValueError('test starts in undeclared suite')
        elif kind == 'group':
            group = event['group']
            suite_id = group.get('suiteID')
            group_id = group.get('id')
            if (not _nonnegative_int(suite_id) or suite_id not in suite_events
                    or not _nonnegative_int(group_id) or group_id in group_ids
                    or 'parentID' not in group):
                raise ValueError('invalid, duplicate or undeclared suite group')
            group_ids.add(group_id)
            if group.get('parentID') is None:
                count = group.get('testCount')
                if suite_id in root_groups or not _nonnegative_int(count) or count == 0:
                    raise ValueError('invalid or duplicate suite root-group test count')
                root_groups[suite_id] = (group_id, count)
    if (len(announced_counts) != 1 or not _nonnegative_int(announced_counts[0])
            or announced_counts[0] != len(RELATED)):
        raise ValueError(f'expected one allSuites count of {len(RELATED)}')
    if len(suite_events) != len(RELATED) or set(suite_events.values()) != set(RELATED):
        raise ValueError(f'incomplete related suite set: {sorted(suite_events.values())}')
    if set(root_groups) != set(suite_events):
        raise ValueError('missing related suite root-group declaration')
    if set(messages) - set(starts):
        raise ValueError('orphaned test output')
    per_suite = {
        suite_id: {
            'suite_path': path,
            'suite_id': suite_id,
            'declared_tests': root_groups[suite_id][1],
            'visible': 0,
            'passed': 0,
            'skipped': 0,
        }
        for suite_id, path in suite_events.items()
    }
    for test_id, test in starts.items():
        suite_id = test.get('suiteID')
        if not _nonnegative_int(suite_id) or suite_id not in per_suite:
            raise ValueError('test belongs to invalid or undeclared suite')
        end = ends[test_id]
        if (type(end.get('hidden')) is not bool or type(end.get('skipped')) is not bool
                or end.get('result') != 'success'
                or any(event.get('type') == 'error' for event in messages.get(test_id, []))):
            raise ValueError(f'non-success or incomplete test in suite {suite_events[suite_id]}')
        if end['hidden']:
            continue
        groups = test.get('groupIDs')
        if not isinstance(groups, list) or root_groups[suite_id][0] not in groups:
            raise ValueError('visible test missing its own suite root group')
        stats = per_suite[suite_id]
        stats['visible'] += 1
        stats['skipped' if end['skipped'] else 'passed'] += 1
    for stats in per_suite.values():
        # The reporter has no suiteDone event. A terminal successful run,
        # complete start/end pairs, the root group's recursive test count,
        # and at least one non-skipped completion prove every requested suite
        # participated rather than merely appearing in an announced count.
        if stats['visible'] != stats['declared_tests']:
            raise ValueError(f'incomplete test count in {stats["suite_path"]}')
        if stats['passed'] == 0:
            raise ValueError(f'no non-skipped test completed in {stats["suite_path"]}')
    return sorted(per_suite.values(), key=lambda item: item['suite_path'])


def verify(path: Path, mode: str, exit_status: int, *, app_root: Path | None = None):
    events = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not events or events[-1].get('type') != 'done':
        raise ValueError('no terminal test JSON event')
    terminal = events[-1].get('success')
    if sum(e.get('type') == 'done' for e in events) != 1:
        raise ValueError('duplicate terminal test event')
    starts, ends, messages = {}, {}, {}
    for event in events:
        event_type = event.get('type')
        if event_type == 'testStart':
            test = event['test']
            test_id = test['id']
            if test_id in starts:
                raise ValueError('reused test ID')
            starts[test_id] = test
        elif event_type == 'testDone':
            test_id = event['testID']
            if test_id not in starts or test_id in ends:
                raise ValueError('missing or duplicate start/end')
            ends[test_id] = event
        elif event_type in ('error', 'print') and 'testID' in event:
            messages.setdefault(event['testID'], []).append(event)
    if set(starts) != set(ends):
        raise ValueError('incomplete test execution')
    if any(end.get('hidden', True) and end.get('result') != 'success' for end in ends.values()):
        raise ValueError('hidden setup or suite error')
    visible = [(t, ends[i], messages.get(i, [])) for i, t in starts.items() if not ends[i].get('hidden', True)]
    if not visible:
        raise ValueError('no visible tests')
    failures = []
    related_suites = None
    if mode in ('base', 'candidate'):
        names = [t['name'] for t, _, _ in visible]
        if len(names) != len(TARGET) or set(names) != set(TARGET):
            raise ValueError(f'wrong target test set: {names}')
        for test, end, info in visible:
            if end.get('skipped') is not False:
                raise ValueError('target test skipped')
            name = test['name']
            expected_failure = mode == 'base' and TARGET[name] is not None
            if expected_failure:
                # Only accept actual failed target assertions; compiler/font/runner
                # failures and an absent fixture cannot certify a regression.
                text = '\n'.join(str(e.get('error', e.get('message', ''))) for e in info)
                if (end.get('result') not in ('failure', 'error')
                        or TARGET[name] not in text
                        or not ('Expected:' in text and 'Actual:' in text)):
                    raise ValueError(f'no demonstrated expected assertion failure: {name}')
                failures.append(name)
            elif end.get('result') != 'success':
                raise ValueError(f'control failed: {name}')
        want_success = mode == 'candidate'
        if terminal is not want_success or exit_status != (0 if want_success else 1):
            raise ValueError('terminal success/exit mismatch')
        if mode == 'base' and len(failures) != 4:
            raise ValueError('expected four concrete baseline finder failures')
    else:
        if terminal is not True or exit_status != 0:
            raise ValueError('related suite not successful')
        related_suites = _verify_related(events, starts, ends, messages, app_root or Path.cwd())
    result = {
        'mode': mode,
        'visible': len(visible),
        'passed': sum(end.get('result') == 'success' and not end.get('skipped') for _, end, _ in visible),
        'skipped': sum(bool(end.get('skipped')) for _, end, _ in visible),
        'demonstrated_failures': failures,
        'terminal_success': terminal,
        'exit_status': exit_status,
    }
    if related_suites is not None:
        result['related_suites'] = related_suites
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('results', type=Path)
    parser.add_argument('mode', choices=('base', 'candidate', 'related'))
    parser.add_argument('exit_status', type=int)
    args = parser.parse_args()
    print(json.dumps(verify(args.results, args.mode, args.exit_status), indent=2))
