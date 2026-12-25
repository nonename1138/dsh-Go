#!/usr/bin/env python3
"""Only a specific native child focus failure is an accepted historical red."""
import argparse
import json
import math
from pathlib import Path

NAMES = {
    'child': 'testChildNativeShortDraftOpens',
    'parent': 'testOrdinaryParentNativeShortDraftOpensAndCollapses',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def finite(state, key):
    value = state[key]
    require(type(value) in (int, float) and math.isfinite(value), 'invalid metric ' + key)
    return value


def metric_state(state, mode):
    require(state['mode'] == mode and state['ready'] is True
            and state['ios'] is True and type(state['runId']) is int,
            'wrong/non-native probe')
    for key in ('fieldLeft', 'fieldRight', 'fieldTop', 'fieldBottom', 'fieldWidth',
                'composerHeight', 'plusTop', 'plusBottom', 'keyboardInset',
                'width', 'height', 'dpr'):
        finite(state, key)
    require(320 <= state['width'] < 600 and state['height'] > 650 and state['dpr'] > 1,
            'wrong compact phone metrics')
    require(abs(state['fieldRight'] - state['fieldLeft'] - state['fieldWidth']) < 0.1
            and 80 < state['fieldWidth'] <= state['width']
            and state['fieldBottom'] > state['fieldTop']
            and state['plusBottom'] > state['plusTop'], 'invalid real bounds')
    require(state['footer'] is (mode == 'parent')
            and state['sentCount'] == 0, 'changed footer or draft sent')
    if mode == 'child':
        require(state['modelWidgets'] == 0, 'unexpected model selector on child')


def assess(subject, tree, attachments, rows, status):
    require(subject in ('baseline', 'fixed'), 'wrong subject')
    statuses = {}

    def visit(node):
        if isinstance(node, dict):
            name = node.get('name', '')
            for mode, expected in NAMES.items():
                if isinstance(name, str) and name.split('(')[0] == expected and node.get('result'):
                    require(mode not in statuses, 'ambiguous duplicate XCTest result')
                    statuses[mode] = node['result']
            for child in node.values():
                visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)
    visit(tree)
    require(set(statuses) == set(NAMES), 'native test results incomplete')
    records = {}
    for record in attachments:
        if isinstance(record, dict) and record.get('mode') in NAMES and 'native' in record:
            mode = record['mode']
            require(mode not in records, 'ambiguous duplicate XCTest attachment')
            records[mode] = record
    require(set(records) == set(NAMES), 'missing native result attachments')
    require(rows and not any(row.get('type') == 'network-denied' for row in rows),
            'missing probe or attempted unexpected HTTP')
    require(set(row.get('mode') for row in rows) == set(NAMES), 'unexpected raw modes')
    for mode, result in records.items():
        require(result['native'] is True and result['keyboardObserved'] is True
                and result['keyboardGone'] is True and result['keyWasHittable'] is True
                and result['softwareKey'].lower() == 'a',
                mode + ' did not observe actual UIKit keyboard/key/dismissal')
        initial, typed, closed = (result[s] for s in ('resting', 'typed', 'closed'))
        for state in (initial, typed, closed):
            metric_state(state, mode)
        require(initial['runId'] == typed['runId'] == closed['runId'], 'mixed launch')
        require(not initial['hasFocus'] and initial['keyboardInset'] < 1
                and initial['draft'] == '' and initial['releaseCount'] == 0,
                'not an initially empty collapsed draft')
        require(typed['hasFocus'] is True and typed['keyboardInset'] > 80
                and typed['draft'].lower() == 'a' and typed['touch'] is True
                and typed['insideField'] is True and typed['endedTaps'] > initial['endedTaps'],
                'missing short text or native touch/focus/inset')
        require(not closed['hasFocus'] and closed['keyboardInset'] < 1
                and closed['releaseCount'] == 1 and closed['draft'] == typed['draft'],
                'keyboard was not actually removed / draft was lost')
        if mode == 'parent':
            require(typed['modelWidgets'] > 0, 'ordinary model footer lost')
        require(abs(closed['fieldWidth'] - initial['fieldWidth']) <= 3
                and closed['fieldBottom'] > closed['plusTop'] + 2
                and initial['fieldBottom'] > initial['plusTop'] + 2,
                'collapse/initial control invalid')

        trace = [row for row in rows if row.get('mode') == mode]
        require({row.get('runId') for row in trace} == {initial['runId']}, 'mixed/missing raw launch')

        def state_index(expected):
            matches = [i for i, row in enumerate(trace) if row.get('type') == 'state'
                       and all(row.get(k) == v for k, v in expected.items())]
            require(matches, 'attachment does not match raw probe state ' + mode)
            return matches[0]
        start_i, typed_i, closed_i = map(state_index, (initial, typed, closed))
        taps = [row['tap'] for row in trace[start_i:typed_i] if row['type'] == 'down'
                and row['kind'] == 'touch' and row['insideField'] is True
                and initial['fieldLeft'] <= row['x'] <= initial['fieldRight']
                and initial['fieldTop'] <= row['y'] <= initial['fieldBottom']]
        require(taps and any(row['type'] == 'up' and row['tap'] in taps
                             and row['kind'] == 'touch' for row in trace[start_i:typed_i]),
                'missing actual completed native tap in resting TextField')
        require(start_i < typed_i < closed_i and any(
            row['type'] == 'release' and row['count'] == 1 for row in trace[typed_i:closed_i]),
            'missing recorded native-tapped fixture release stimulus')
        delta = typed['fieldWidth'] - initial['fieldWidth']
        height_delta = typed['composerHeight'] - initial['composerHeight']
        wide = delta > 20
        two = typed['fieldBottom'] <= typed['plusTop'] + 2
        valid = wide and two and height_delta > 15
        require(result['widened'] is wide and result['twoRows'] is two and result['valid'] is valid,
                'summary does not match geometry')
        if mode == 'child' and subject == 'baseline':
            require(statuses[mode] == 'Failed' and not valid and not wide and not two
                    and abs(delta) <= 3 and abs(height_delta) <= 3,
                    'baseline did not reproduce the specific narrow short-draft defect')
        else:
            require(statuses[mode] == 'Passed' and valid, 'native expansion/control failed: ' + mode)
    require(status == (65 if subject == 'baseline' else 0), 'wrong xcodebuild exit for evidenced result')
    return {'subject': subject, 'conclusion': 'specific native red reproduced' if subject == 'baseline'
            else 'native green verified', 'tests': statuses, 'nativeCases': records}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--subject', choices=['baseline', 'fixed'], required=True)
    parser.add_argument('--tests', type=Path, required=True)
    parser.add_argument('--attachments', type=Path, required=True)
    parser.add_argument('--pointers', type=Path, required=True)
    parser.add_argument('--xcode-status', type=int, required=True)
    args = parser.parse_args()
    records = []
    for p in args.attachments.rglob('*'):
        if not p.is_file() or p.stat().st_size > 32768:
            continue
        try:
            records.append(json.loads(p.read_text()))
        except (UnicodeError, ValueError, OSError):
            pass
    try:
        result = assess(args.subject, json.loads(args.tests.read_text()), records,
                        [json.loads(line) for line in args.pointers.read_text().splitlines() if line.strip()],
                        args.xcode_status)
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise SystemExit('INCONCLUSIVE/FAIL: ' + str(error)) from error
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
