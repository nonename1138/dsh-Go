"""Synthetic mutations check the evidence validator, not native iOS behavior."""
import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('gate', Path(__file__).with_name('check-results.py'))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def fixture(subject):
    tests, records, trace = [], [], []
    for i, (case, (name, viewer, close, kind)) in enumerate(gate.CASES.items()):
        red = subject == 'baseline' and case != 'attachment'
        tests.append({'name': name + '()', 'result': 'Failed' if red else 'Passed'})
        route = ('Preview' if subject == 'fixed' else '') + kind + '<void>'
        states = {}
        for serial, stage in enumerate(['initial','pre','hidden','shown','returned','retap'], 1):
            focus = stage in ('pre','hidden','retap') or (stage == 'returned' and red)
            inset = 320 if stage in ('pre','retap') or (stage == 'returned' and red) else 0
            state = dict(runId=i+1, serial=serial, mode=case, ios=True, ready=True, width=402, height=874, locale='en', backLabel='Back', closeLabel='Close',
                focus=focus, inset=inset, draft='' if stage=='initial' else gate.DRAFT, touches=serial-1,
                hides=int(serial >= 3), pushed=int(serial >= 4), popped=int(serial >= 5),
                viewers=[viewer] if stage=='shown' else [], route=route if serial>=4 else '',
                returnedFocusEver=red and serial>=5, returnedInsetMax=320 if red and serial>=5 else 0)
            states[stage] = state
            trace.append({'type':'state', **state})
            if serial > 1:
                trace.append({'type':'pointer','runId':i+1,'mode':case,'kind':'touch','touches':serial-1})
        records.append(dict(case=case, native=True, valid=not red, red=red, viewer=viewer, close=close, states=states,
                          keyboard=dict(initial=False,before=True,hidden=False,during=False,returned=red,retap=True)))
    return [tests, records, trace, 65 if subject == 'baseline' else 0]


class TestGate(unittest.TestCase):
    def test_exact_pair(self):
        self.assertEqual(gate.check('baseline', *fixture('baseline'))['conclusion'], 'six native red reproduced, control passed')
        self.assertEqual(gate.check('fixed', *fixture('fixed'))['conclusion'], 'seven native green verified')

    def test_reject_build_failure_wrong_direction(self):
        for args in [fixture('baseline'),fixture('fixed')]:
            bad=copy.deepcopy(args); bad[0].pop(); self.assertRaises(ValueError, gate.check, 'baseline', *bad)
        bad=fixture('baseline'); bad[3]=66; self.assertRaises(ValueError, gate.check, 'baseline', *bad)
        self.assertRaises(ValueError, gate.check, 'fixed', *fixture('baseline'))
        self.assertRaises(ValueError, gate.check, 'baseline', *fixture('fixed'))

    def test_requires_hidden_focused_native_keyboard(self):
        for stage,key,value in [('pre','inset',0),('hidden','focus',False),('shown','viewers',[]),
                                ('returned','draft',''),('retap','inset',0),('initial','locale','zh'),('initial','inset',320)]:
            args=fixture('fixed')
            row=args[1][0]['states'][stage]; row[key]=value
            for raw in args[2]:
                if raw.get('type')=='state' and raw.get('runId')==row['runId'] and raw.get('serial')==row['serial']:
                    raw[key]=value
            self.assertRaises(ValueError,gate.check,'fixed',*args)
        args=fixture('fixed'); args[1][0]['keyboard']['before']=False
        self.assertRaises(ValueError,gate.check,'fixed',*args)

    def test_reject_incidental_trace_and_wrong_case(self):
        for key,value in [('touches',999),('runId',42),('draft','unrelated')]:
            args=fixture('baseline'); args[2][0][key]=value
            self.assertRaises(ValueError,gate.check,'baseline',*args)
        args=fixture('fixed')
        args[2]=[r for r in args[2] if r.get('type')!='pointer']
        self.assertRaises(ValueError,gate.check,'fixed',*args)
        args=fixture('fixed'); args[2].append({'type':'network-denied'})
        self.assertRaises(ValueError,gate.check,'fixed',*args)

    def test_transient_keyboard_not_green_and_control_required(self):
        args=fixture('fixed'); row=args[1][0]['states']['returned']
        row['returnedInsetMax']=240
        for raw in args[2]:
            if raw.get('type')=='state' and raw.get('runId')==row['runId'] and raw.get('serial')==row['serial']:
                raw['returnedInsetMax']=240
        self.assertRaises(ValueError,gate.check,'fixed',*args)
        args=fixture('baseline'); args[0][-1]['result']='Failed'
        self.assertRaises(ValueError,gate.check,'baseline',*args)


if __name__=='__main__':
    unittest.main()
