"""Synthetic stage receipt controls; no platform tests have run here."""
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("check",Path(__file__).with_name("check-stage-receipts.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def sample(subject):
    rows=[]
    for i,name in enumerate(m.STAGES):
        code=2 if name.startswith("fresh-profile-") else 65 if subject=="baseline" and name=="test-without-building" else 0
        rows.extend([{"stage":name,"event":"started","startEpoch":i*10,"deadlineEpoch":2700,"requestedCapSeconds":30,
                      "actualCapSeconds":30,"reserveSeconds":0},
                     {"stage":name,"event":"finished","status":"exited","exitCode":code,"endEpoch":i*10+3,"elapsedSeconds":3}])
    return rows


class Check(unittest.TestCase):
    def reject(self, alter, subject="baseline"):
        r=sample(subject);alter(r)
        with self.assertRaises(ValueError):m.assess(r,subject)
    def test_good_baseline(self):self.assertTrue(m.assess(sample("baseline"),"baseline")["singleBuildForTesting"])
    def test_good_fixed(self):self.assertTrue(m.assess(sample("fixed"),"fixed")["testWithoutBuilding"])
    def test_missing_end(self):self.reject(lambda r:r.pop())
    def test_duplicate_build(self):self.reject(lambda r:r.extend(r[42:44]))
    def test_stage_timeout(self):self.reject(lambda r:r[43].update(status="timeout",exitCode=124))
    def test_build_failure(self):self.reject(lambda r:r[43].update(exitCode=65))
    def test_false_green_baseline(self):self.reject(lambda r:r[49].update(exitCode=0))
    def test_false_red_fixed(self):self.reject(lambda r:r[49].update(exitCode=65),"fixed")
    def test_unexpected_existing_app(self):self.reject(lambda r:r[17].update(exitCode=0))
    def test_beyond_deadline(self):self.reject(lambda r:r[-1].update(endEpoch=2800))
    def test_reordered(self):self.reject(lambda r:r.__setitem__(slice(0,4),r[2:4]+r[0:2]))


if __name__=="__main__":unittest.main(verbosity=2)
