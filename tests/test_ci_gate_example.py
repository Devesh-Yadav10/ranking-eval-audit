import json
import subprocess
import sys
import unittest
from pathlib import Path

from ranking_eval_audit import audit_graded


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
GRADED = EXAMPLES / "graded"
CI_GATE = EXAMPLES / "ci-gate"


class CiGateExampleTests(unittest.TestCase):
    def report(self, baseline):
        return audit_graded(
            GRADED / "queries.csv", GRADED / "challenger.csv",
            GRADED / "judgments.csv", [1], baseline_path=baseline,
        )

    def run_gate(self, report, *options):
        return subprocess.run(
            [sys.executable, str(CI_GATE / "check.py"), "--k", "1",
             "--min-retrieval-delta", "-0.01", "--min-ndcg-delta", "0.1", *options],
            input=json.dumps(report), text=True, capture_output=True, check=False,
        )

    def test_documented_reports_pass_or_fail_at_same_thresholds(self):
        passing = self.run_gate(self.report(GRADED / "baseline.csv"))
        failing = self.run_gate(self.report(CI_GATE / "baseline-alternative.csv"))
        self.assertEqual(passing.returncode, 0, passing.stderr)
        self.assertEqual(failing.returncode, 1, failing.stderr)
        self.assertIn("PASS Retrieval", failing.stdout)
        self.assertIn("FAIL Ranking", failing.stdout)

    def test_nonfinite_thresholds_and_tolerance_are_rejected(self):
        report = self.report(GRADED / "baseline.csv")
        for option, value in (
            ("--min-retrieval-delta", "nan"),
            ("--min-ndcg-delta", "nan"),
            ("--tolerance", "inf"),
        ):
            with self.subTest(option=option):
                result = self.run_gate(report, f"{option}={value}")
                self.assertEqual(result.returncode, 2)
                self.assertIn(f"{option} must be finite", result.stderr)

    def test_oversized_integer_is_an_input_error(self):
        report = self.report(GRADED / "baseline.csv")
        report["challenger"]["mean_candidate_recall"] = 10**400
        result = self.run_gate(report)
        self.assertEqual(result.returncode, 2)
        self.assertIn("challenger.mean_candidate_recall", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.stdout, "")
