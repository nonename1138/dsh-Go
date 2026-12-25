#!/usr/bin/env python3
"""Synthetic checker tests: are malformed/absent observations rejected?
These are NOT real native UI events. The native CI suite is separate.
"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile

CHECK = Path(__file__).with_name('check-results.py')
NAMES = ('testCodeNativeRightwardAfterSeparateLeftwardSwipe', 'testTableNativeRightwardAfterSeparateLeftwardSwipe', 'testOrdinaryEdgeOpensAndClosesAndVerticalDoesNotOpen')

def fixture(subject):
    base = subject == 'baseline'
    statuses = ('Failed','Failed','Passed') if base else ('Passed',)*3
    tests = {'testNodes':[{'name':name+'()','result':status} for name,status in zip(NAMES,statuses)]}
    records=[]; rows=[]
    for i,case in enumerate(('code','table')):
        rec={'case':case,'valid':not base,'moved':not base,'before':130,'after':130 if base else 75,
             'drawerEver':base,'panelEver':False,'drawer':False,'panel':False,
             'windowSamples':2,'slop':18,'touch':True,'startInside':True,'native':True}
        records.append(rec)
        for row in [
            {'type':'down','gesture':1,'kind':'touch'},
            {'type':'move','gesture':1,'dx':-40,'dy':0},
            {'type':'up','gesture':1},
            {'type':'state','gesture':1,'endedGesture':1,'offset':rec['before']},
            {'type':'down','gesture':2,'kind':'touch'},
            {'type':'move','gesture':2,'dx':10,'dy':0},
            {'type':'up','gesture':2},
            {'type':'state','gesture':2,'endedGesture':2,'offset':rec['after'],'drawerEver':base,'panelEver':False},
        ]:rows.append({'runId':i+100,'mode':case,**row})
    return tests,records,rows,1 if base else 0

def run(name,subject,expect,mutator=lambda _:None):
    data=list(fixture(subject)); mutator(data)
    tests,records,rows,status=data
    with tempfile.TemporaryDirectory() as path:
        p=Path(path);(p/'attachments').mkdir();(p/'tests.json').write_text(json.dumps(tests));(p/'pointers.jsonl').write_text('\n'.join(map(json.dumps,rows)))
        for i,rec in enumerate(records):(p/'attachments'/f'{i}.json').write_text(json.dumps(rec))
        result=subprocess.run([sys.executable,str(CHECK),'--subject',subject,'--tests',str(p/'tests.json'),'--attachments',str(p/'attachments'),'--pointers',str(p/'pointers.jsonl'),'--xcode-status',str(status)],capture_output=True,text=True)
        assert (result.returncode==0)==expect,(name,result.returncode,result.stdout,result.stderr)
        print(json.dumps({'case':name,'expectedAccept':expect,'accepted':result.returncode==0}))

run('exact baseline red','baseline',True)
run('exact fixed green','fixed',True)
run('missing attachment','baseline',False,lambda d:d[1].pop())
run('coalesced-away threshold sample','baseline',False,lambda d:next(x for x in d[2] if x['type']=='move' and x['gesture']==2).update(dx=40))
run('baseline scroll moved','baseline',False,lambda d:d[1][0].update(after=100,moved=True))
run('fixed raw mismatch','fixed',False,lambda d:next(x for x in d[2] if x.get('endedGesture')==2).update(offset=200))
run('native control failed','baseline',False,lambda d:d[0]['testNodes'][2].update(result='Failed'))
run('unexpected network','fixed',False,lambda d:d[2].append({'type':'network-denied'}))
run('duplicate stale launch','fixed',False,lambda d:d[2].append({'mode':'code','runId':999,'type':'down'}))
run('xcode status inconsistent','fixed',False,lambda d:d.__setitem__(3,1))
print('10/10 synthetic result-checker boundary cases passed; no simulator test run')
