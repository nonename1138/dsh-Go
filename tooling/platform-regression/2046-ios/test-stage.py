"""Synthetic deadline/receipt controls. Never execute macOS/Xcode locally."""
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import stage


class Stages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.start = time.time()

    def tearDown(self):
        self.tmp.cleanup()

    def receipts(self):
        return [json.loads(line) for line in (self.out / "stage-receipts.jsonl").read_text().splitlines()]

    def run_python(self, name, code, cap=2, **kwargs):
        return stage.stage(self.out, name, cap, [sys.executable, "-c", code], self.start, **kwargs)

    def test_success(self):
        self.assertEqual(self.run_python("pass", "print('ok')"), 0)
        self.assertEqual((self.out / "pass.log").read_text().strip(), "ok")
        r = self.receipts()
        self.assertEqual([x["event"] for x in r], ["started", "finished"])
        self.assertEqual(r[-1]["status"], "exited")

    def test_test_failure_is_not_success(self):
        self.assertEqual(self.run_python("red", "raise SystemExit(65)"), 65)
        self.assertEqual(self.receipts()[-1]["exitCode"], 65)

    def test_timeout_is_not_expected_test_failure(self):
        self.assertEqual(self.run_python("sleep", "import time;time.sleep(30)", cap=0.15), 124)
        self.assertEqual(self.receipts()[-1]["status"], "timeout")

    def test_exhausted_global_deadline(self):
        self.assertEqual(stage.stage(self.out, "late", 1, [sys.executable, "-c", "print('bad')"],
                                    time.time() - stage.WORK_SECONDS - 1), 124)
        self.assertFalse((self.out / "late.log").exists())
        self.assertEqual(self.receipts()[-1]["status"], "deadline")

    def test_reserve_prevents_build_eating_test_budget(self):
        self.assertEqual(self.run_python("reserve", "print('bad')", reserve=stage.WORK_SECONDS), 124)
        self.assertEqual(self.receipts()[-1]["status"], "deadline")

    def test_no_retry(self):
        self.assertEqual(self.run_python("same", "pass"), 0)
        with self.assertRaises(ValueError):
            self.run_python("same", "pass")

    def test_split_json_stdout(self):
        out, err = self.out / "raw.json", self.out / "stderr.log"
        self.assertEqual(self.run_python("json", "import sys; print('{}');print('diag',file=sys.stderr)",
                                         stdout=out, stderr=err), 0)
        self.assertEqual(json.loads(out.read_text()), {})
        self.assertEqual(err.read_text().strip(), "diag")

    def test_missing_executable(self):
        self.assertEqual(stage.stage(self.out, "missing", 2, [str(self.out/"does-not-exist")], self.start), 127)
        self.assertEqual(self.receipts()[-1]["status"], "spawn-error")


if __name__ == "__main__":
    unittest.main(verbosity=2)
