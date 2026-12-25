#!/usr/bin/env python3
"""Accept historical red only if native key+focus preconditions and all six
specific route regressions reproduced. Missing/failed setup is inconclusive."""
import argparse
import json
from pathlib import Path

CASES = {
    'plugin': ('testPluginPicture', 'MediaViewerPage', 'Back', 'PageRouteBuilder'),
    'generated': ('testGeneratedImage', 'MediaViewerPage', 'Back', 'PageRouteBuilder'),
    'markdown': ('testMarkdownToolImage', 'ImageViewerPage', 'Back', 'MaterialPageRoute'),
    'artifact': ('testArtifactImage', 'ArtifactPreviewPage', 'Back', 'MaterialPageRoute'),
    'single': ('testLegacySingle', 'ImageViewerPage', 'Back', 'MaterialPageRoute'),
    'gallery': ('testLegacyGallery', 'ImageViewerPage', 'Back', 'MaterialPageRoute'),
    'attachment': ('testOriginalAttachmentControl', 'ImagePager', 'Close', 'PageRouteBuilder'),
}
DRAFT = 'synthetic retained draft'


def require(condition, message):
    if not condition:
        raise ValueError('INCONCLUSIVE/FAIL: ' + message)


def check(subject, tests, attachments, trace, xcode_status):
    statuses = {}
    def visit(node):
        if isinstance(node, dict):
            name = node.get('name', '')
            for key, (test, *_rest) in CASES.items():
                if isinstance(name, str) and name.split('(')[0] == test and node.get('result'):
                    require(key not in statuses, 'duplicate case ' + key)
                    statuses[key] = node['result']
            for child in node.values():
                visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)
    visit(tests)
    require(set(statuses) == set(CASES), 'missing native XCTest method result(s)')
    records = {}
    for row in attachments:
        if isinstance(row, dict) and row.get('case') in CASES and 'native' in row:
            case = row['case']
            require(case not in records, 'duplicate native attachment ' + case)
            records[case] = row
    require(set(records) == set(CASES), 'missing native proof attachment(s)')
    require(not any(row.get('type') == 'network-denied' for row in trace), 'unexpected network operation')
    stages = ['initial', 'pre', 'hidden', 'shown', 'returned', 'retap']
    for case, evidence in records.items():
        test, viewer, close, route_type = CASES[case]
        states = evidence['states']
        keyboard = evidence['keyboard']
        require(evidence.get('native') is True and evidence.get('viewer') == viewer and evidence.get('close') == close,
                'not native actual viewer/close ' + case)
        require(set(states) == set(stages) and set(keyboard) == {'initial','before','hidden','during','returned','retap'},
                'incomplete state/keyboard evidence ' + case)
        runids = {states[s]['runId'] for s in stages}
        raw = [r for r in trace if r.get('mode') == case]
        require(len(runids) == 1 and {r.get('runId') for r in raw} == runids, 'ambiguous or missing raw trace ' + case)
        require(all(states[s]['mode'] == case and states[s]['ios'] is True and states[s]['ready'] is True and states[s]['locale']=='en' and states[s]['backLabel']=='Back' and states[s]['closeLabel']=='Close' for s in stages),
                'not actual iOS fixture or mode ' + case)
        serials = [states[s]['serial'] for s in stages]
        require(all(a < b for a,b in zip(serials,serials[1:])), 'non-increasing actual lifecycle samples ' + case)
        for name, serial in zip(stages, serials):
            matches = [r for r in raw if r.get('type') == 'state' and r.get('serial') == serial]
            require(len(matches) == 1, 'missing/duplicate independent app state ' + case + '/' + name)
            match = {k:v for k,v in matches[0].items() if k != 'type'}
            require(match == states[name], 'XCUI attachment and raw app state disagree ' + case + '/' + name)
        initial, pre, hidden, shown, returned, retap = [states[s] for s in stages]
        require(initial['draft'] == '' and not initial['focus'] and initial['inset']<=2 and keyboard['initial'] is False and initial['pushed'] == initial['popped'] == 0,
                'unexpected initial state ' + case)
        require(all(s['draft'] == DRAFT for s in (pre,hidden,shown,returned,retap)), 'draft not preserved ' + case)
        require(pre['focus'] is True and pre['inset'] > 100 and keyboard['before'] is True,
                'initial real software keyboard missing ' + case)
        require(hidden['focus'] is True and hidden['inset'] <= 2 and hidden['hides'] == 1 and keyboard['hidden'] is False,
                'real hidden-focused precondition not reproduced ' + case)
        require(not shown['focus'] and shown['inset'] <= 2 and keyboard['during'] is False and
                shown['pushed'] == 1 and shown['popped'] == 0 and viewer in shown['viewers'],
                'actual viewer transition missing ' + case)
        expected_route = ('Preview' if subject == 'fixed' else '') + route_type
        require(shown['route'].startswith(expected_route) and
                ((subject == 'fixed') == shown['route'].startswith('Preview')),
                'incorrect historical route type ' + case)
        require(returned['pushed'] == returned['popped'] == 1 and returned['viewers'] == [],
                'viewer did not actually pop ' + case)
        require(retap['focus'] is True and retap['inset'] > 100 and keyboard['retap'] is True,
                'editor did not work on explicit native retap ' + case)
        touch_counts = [states[s]['touches'] for s in stages]
        require(all(a < b for a,b in zip(touch_counts,touch_counts[1:])), 'native touch transitions absent ' + case)
        pointer_counts = {r.get('touches') for r in raw if r.get('type') == 'pointer' and r.get('kind') == 'touch'}
        require(set(touch_counts[1:]).issubset(pointer_counts), 'independent real touch events missing ' + case)
        valid = (not returned['focus'] and returned['inset'] <= 2 and keyboard['returned'] is False
                 and not returned['returnedFocusEver'] and returned['returnedInsetMax'] <= 2)
        red = (returned['focus'] is True and returned['inset'] > 100 and keyboard['returned'] is True
               and returned['returnedFocusEver'] is True and returned['returnedInsetMax'] > 100)
        require(evidence['valid'] is valid and evidence['red'] is red, 'incorrect attachment verdict ' + case)
        expected_red = subject == 'baseline' and case != 'attachment'
        require((statuses[case] == 'Failed' and red and not valid) if expected_red else
                (statuses[case] == 'Passed' and valid and not red),
                'specific keyboard restoration not proven ' + case)
    require(xcode_status == (65 if subject == 'baseline' else 0), 'Xcode exit status not consistent with exact test outcomes')
    return {'subject': subject, 'nativeCases': records, 'testResults': statuses,
            'conclusion': 'six native red reproduced, control passed' if subject == 'baseline' else 'seven native green verified'}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--subject', choices=['baseline','fixed'], required=True)
    p.add_argument('--tests', type=Path, required=True)
    p.add_argument('--attachments', type=Path, required=True)
    p.add_argument('--trace', type=Path, required=True)
    p.add_argument('--xcode-status', type=int, required=True)
    a = p.parse_args()
    records = []
    for f in a.attachments.rglob('*'):
        if not f.is_file() or f.stat().st_size > 65536:
            continue
        try:
            records.append(json.loads(f.read_text()))
        except (UnicodeError,ValueError,OSError):
            continue
    trace = [json.loads(line) for line in a.trace.read_text().splitlines() if line.strip()]
    try:
        print(json.dumps(check(a.subject, json.loads(a.tests.read_text()), records, trace, a.xcode_status), indent=2, sort_keys=True))
    except (ValueError,KeyError,TypeError) as error:
        raise SystemExit(str(error))

if __name__ == '__main__':
    main()
