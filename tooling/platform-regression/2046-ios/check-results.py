#!/usr/bin/env python3
"""Reject infrastructure errors, incidental gestures and missing evidence.

A baseline is an expected red only if *both* wide-content native gesture tests
actually measured the specific conflict and all ordinary controls passed.
"""
import argparse
import json
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('--subject', choices=['baseline', 'fixed'], required=True)
p.add_argument('--tests', type=Path, required=True)
p.add_argument('--attachments', type=Path, required=True)
p.add_argument('--pointers', type=Path, required=True)
p.add_argument('--xcode-status', type=int, required=True)
a = p.parse_args()

def require(condition, message):
    if not condition:
        raise SystemExit('INCONCLUSIVE/FAIL: ' + message)

names = {
    'code': 'testCodeNativeRightwardAfterSeparateLeftwardSwipe',
    'table': 'testTableNativeRightwardAfterSeparateLeftwardSwipe',
    'control': 'testOrdinaryEdgeOpensAndClosesAndVerticalDoesNotOpen',
}
statuses = {}
def visit(node):
    if isinstance(node, dict):
        name = node.get('name', '')
        for key, prefix in names.items():
            if isinstance(name, str) and name.split('(')[0] == prefix and node.get('result'):
                require(key not in statuses, 'ambiguous duplicate testcase ' + key)
                statuses[key] = node['result']
        for child in node.values():
            visit(child)
    elif isinstance(node, list):
        for child in node:
            visit(child)
visit(json.loads(a.tests.read_text()))
require(set(statuses) == set(names), 'missing testcase result(s): ' + str(statuses))
require(statuses['control'] == 'Passed', 'native ordinary control failed')

records = {}
# xcresulttool exports attachments with different filenames on different Xcode
# revisions. Parse the tiny JSON payload, not a guessed filename or stdout.
for file in a.attachments.rglob('*'):
    if not file.is_file() or file.stat().st_size > 32768:
        continue
    try:
        record = json.loads(file.read_text())
    except (UnicodeError,ValueError,OSError):
        continue
    if isinstance(record,dict) and record.get('case') in ('code','table') and 'native' in record:
        key=record['case']; require(key not in records,'duplicate attachment '+key); records[key]=record
require(set(records)=={'code','table'},'missing native proof attachment(s)')

# The app's own raw stream is independent of XCTest's attachment summary.
rows=[json.loads(line) for line in a.pointers.read_text().splitlines() if line.strip()]
require(not any(row.get('type')=='network-denied' for row in rows),'unexpected attempted network operation')
for case, evidence in records.items():
    require(evidence.get('native') is True and evidence.get('touch') is True and evidence.get('startInside') is True,'non-touch/outside-content gesture '+case)
    require(evidence.get('windowSamples',0)>0 and evidence.get('slop',0)>8,'missing actual native threshold sample '+case)
    ids={row.get('runId') for row in rows if row.get('mode')==case}
    require(len(ids)==1 and None not in ids,'ambiguous or absent mode-specific launch trace '+case)
    mode=[row for row in rows if row.get('mode')==case]
    move=[row for row in mode if row.get('type')=='move' and row.get('gesture')==2]
    require(any(8<=row.get('dx',0)<=evidence['slop'] and abs(row.get('dx',0))>abs(row.get('dy',0)) for row in move),'no matching raw discrete movement '+case)
    require(any(row.get('type')=='down' and row.get('gesture')==2 and row.get('kind')=='touch' for row in mode),'no second native touch down '+case)
    require(any(row.get('type')=='up' and row.get('gesture')==1 for row in mode) and any(row.get('type')=='up' and row.get('gesture')==2 for row in mode),'left and right not separate completed gestures '+case)
    first_states=[row for row in mode if row.get('type')=='state' and row.get('endedGesture')==1 and row.get('gesture')==1]
    second_states=[row for row in mode if row.get('type')=='state' and row.get('endedGesture')==2 and row.get('gesture')==2]
    require(first_states and second_states,'missing independent post-release scroll states '+case)
    require(abs(first_states[-1]['offset']-evidence['before'])<2 and abs(second_states[-1]['offset']-evidence['after'])<2,'attachment/raw position mismatch '+case)
    require(second_states[-1]['drawerEver']==evidence['drawerEver'] and second_states[-1]['panelEver']==evidence['panelEver'],'attachment/raw drawer mismatch '+case)
    if a.subject=='baseline':
        require(statuses[case]=='Failed' and evidence.get('drawerEver') is True and evidence.get('panelEver') is False and evidence.get('moved') is False and evidence.get('valid') is False,'baseline did not reproduce exact conflict '+case)
        require(abs(evidence['before']-evidence['after'])<5,'baseline inner scroll was not stationary '+case)
    else:
        require(statuses[case]=='Passed' and evidence.get('valid') is True and evidence.get('moved') is True and evidence.get('drawerEver') is False and evidence.get('panelEver') is False and evidence.get('drawer') is False and evidence.get('panel') is False,'fixed case failed native control '+case)
        require(evidence['before']-evidence['after']>30,'fixed inner scroll did not move '+case)
require((a.xcode_status!=0)==(a.subject=='baseline'),'xcodebuild status inconsistent with test evidence')
print(json.dumps({'subject':a.subject,'nativeCases':records,'testResults':statuses,'conclusion':'specific native red reproduced' if a.subject=='baseline' else 'native green verified'},indent=2))
