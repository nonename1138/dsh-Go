"""Synthetic checker unit tests, NOT simulator evidence."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('check_results', Path(__file__).with_name('check-results.py'))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def specimen(subject):
    attachments, rows, tests = [], [], []
    for mode, rid in (('child', 11), ('parent', 12)):
        accepted = subject == 'fixed' or mode == 'parent'
        initial = {'mode': mode, 'runId': rid, 'ready': True, 'ios': True, 'width': 402,
                   'height': 874, 'dpr': 3, 'fieldLeft': 50, 'fieldRight': 250,
                   'fieldTop': 790, 'fieldBottom': 826, 'fieldWidth': 200,
                   'composerHeight': 44, 'plusTop': 790, 'plusBottom': 826,
                   'keyboardInset': 0, 'hasFocus': False, 'draft': '', 'footer': mode == 'parent',
                   'modelWidgets': int(mode == 'parent'), 'sentCount': 0, 'taps': 0,
                   'endedTaps': 0, 'insideField': False, 'touch': False, 'releaseCount': 0}
        typed = {**initial, 'fieldTop': 490, 'fieldBottom': 526,
                 'plusTop': 528 if accepted else 490, 'plusBottom': 564 if accepted else 526,
                 'fieldLeft': 20 if accepted else 50, 'fieldWidth': 340 if accepted else 200,
                 'fieldRight': 360 if accepted else 250, 'composerHeight': 85 if accepted else 44,
                 'keyboardInset': 302, 'hasFocus': True, 'draft': 'A', 'taps': 1,
                 'endedTaps': 1, 'insideField': True, 'touch': True}
        closed = {**initial, 'draft': 'A', 'taps': 1, 'endedTaps': 1, 'insideField': True,
                  'touch': True, 'releaseCount': 1}
        attachments.append({'mode': mode, 'native': True, 'keyboardObserved': True, 'keyboardGone': True,
                            'keyWasHittable': True, 'softwareKey': 'A',
                            'resting': initial, 'typed': typed, 'closed': closed,
                            'widened': accepted, 'twoRows': accepted, 'valid': accepted})
        row = lambda **kw: {'runId': rid, 'mode': mode, **kw}
        rows += [row(type='state', **{k:v for k,v in initial.items() if k not in ('runId','mode')}),
                 row(type='down', tap=1, kind='touch', insideField=True, x=100, y=805),
                 row(type='up', tap=1, kind='touch'),
                 row(type='state', **{k:v for k,v in typed.items() if k not in ('runId','mode')}),
                 row(type='release', count=1),
                 row(type='state', **{k:v for k,v in closed.items() if k not in ('runId','mode')})]
        tests.append({'name': mod.NAMES[mode] + '()', 'result': 'Passed' if accepted else 'Failed'})
    return [subject, {'testNodes': tests}, attachments, rows, 65 if subject == 'baseline' else 0]


class TestGate(unittest.TestCase):
    def reject(self, alter, subject='baseline'):
        args = specimen(subject)
        alter(args)
        with self.assertRaises(ValueError):
            mod.assess(*args)

    def test_exact_red(self):
        self.assertEqual(mod.assess(*specimen('baseline'))['conclusion'], 'specific native red reproduced')

    def test_exact_green(self):
        self.assertEqual(mod.assess(*specimen('fixed'))['conclusion'], 'native green verified')

    def test_absent_attachment(self):
        self.reject(lambda a: a[2].pop())

    def test_hardware_or_fake_key(self):
        self.reject(lambda a: a[2][0].update(keyWasHittable=False))

    def test_no_flutter_inset(self):
        self.reject(lambda a: a[2][0]['typed'].update(keyboardInset=0))

    def test_failed_parent_control(self):
        self.reject(lambda a: a[1]['testNodes'][1].update(result='Failed'))

    def test_network_attempt(self):
        self.reject(lambda a: a[3].append({'type': 'network-denied'}))

    def test_missing_native_touch(self):
        self.reject(lambda a: a[3].__setitem__(1, {**a[3][1], 'kind':'mouse'}))

    def test_no_release(self):
        self.reject(lambda a: a[3].pop(4))

    def test_draft_lost(self):
        self.reject(lambda a: a[2][0]['closed'].update(draft=''))

    def test_added_child_model(self):
        self.reject(lambda a: a[2][0]['typed'].update(modelWidgets=1, footer=True), 'fixed')

    def test_geometry_false_summary(self):
        self.reject(lambda a: a[2][0].update(valid=True))

    def test_duplicate_launch(self):
        self.reject(lambda a: a[3].append({**a[3][0], 'runId':999}))

    def test_build_error_status(self):
        self.reject(lambda a: a.__setitem__(4, 127))


if __name__ == '__main__':
    unittest.main(verbosity=2)
