import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "unequal-judged-coverage"


class UnequalJudgedCoverageExampleTests(unittest.TestCase):
    def test_cli_pools_actual_returned_positions(self):
        report = json.loads(subprocess.check_output([
            sys.executable, str(ROOT / "ranking_eval_audit.py"),
            str(EXAMPLE / "queries.csv"), str(EXAMPLE / "candidates.csv"),
            "--judgments", str(EXAMPLE / "judgments.csv"), "--k", "3",
        ]))
        self.assertEqual(report["cohort"]["input_queries"], 2)
        self.assertEqual(report["cohort"]["metric_queries"], 2)
        run = report["challenger"]
        self.assertEqual(run["no_relevant_candidate_query_ids"], ["q-long"])
        metrics = run["metrics"]["3"]
        self.assertEqual(metrics["returned_items"], 4)
        self.assertEqual(metrics["judged_items"], 1)
        self.assertEqual(metrics["judged_fraction"], 1 / 4)
        self.assertEqual(metrics["recall"], 0.5)
