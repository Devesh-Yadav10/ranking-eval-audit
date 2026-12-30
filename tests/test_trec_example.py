import csv
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ranking_eval_audit import audit_graded


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "trec"


class TrecExampleTests(unittest.TestCase):
    def test_conversion_matches_bundled_csvs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("qrels.txt", "run.txt", "convert.py"):
                shutil.copyfile(EXAMPLE / name, root / name)
            subprocess.run([sys.executable, str(root / "convert.py")], check=True)
            for name in ("judgments.csv", "candidates.csv"):
                with (root / name).open(newline="", encoding="utf-8") as actual, (
                    EXAMPLE / name
                ).open(newline="", encoding="utf-8") as expected:
                    self.assertEqual(list(csv.reader(actual)), list(csv.reader(expected)))

    def test_expected_metrics_and_distinct_judgment_states(self):
        report = audit_graded(
            EXAMPLE / "queries.csv", EXAMPLE / "candidates.csv",
            EXAMPLE / "judgments.csv", [1, 2, 3],
        )
        run = report["challenger"]
        self.assertEqual(report["cohort"]["metric_queries"], 1)
        self.assertEqual(run["candidate_hit_rate"], 1)
        self.assertEqual(run["mean_candidate_recall"], 0.5)
        expected = (7 / math.log2(3)) / (7 + 1 / math.log2(3))
        for k, recall, ndcg, judged_fraction in (
            ("1", 0, 0, 0), ("2", 0.5, expected, 0.5),
            ("3", 0.5, expected, 2 / 3),
        ):
            with self.subTest(k=k):
                metrics = run["metrics"][k]
                self.assertAlmostEqual(metrics["recall"], recall)
                self.assertAlmostEqual(metrics["ndcg"], ndcg)
                self.assertAlmostEqual(metrics["judged_fraction"], judged_fraction)
