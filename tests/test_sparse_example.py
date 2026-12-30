import unittest
from pathlib import Path

from ranking_eval_audit import audit_graded

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "sparse-judgments"


class SparseExampleTests(unittest.TestCase):
    def test_shared_judgment_expansion_reverses_comparison(self):
        def report(phase):
            return audit_graded(
                EXAMPLE / "queries.csv", EXAMPLE / "challenger.csv",
                EXAMPLE / f"judgments-{phase}.csv", [1, 2],
                baseline_path=EXAMPLE / "baseline.csv",
            )

        initial, expanded = report("initial"), report("expanded")
        self.assertEqual(initial["cohort"], expanded["cohort"])
        self.assertEqual(initial["cohort"]["metric_queries"], 2)
        self.assertAlmostEqual(initial["challenger"]["metrics"]["1"]["ndcg"], .5)
        self.assertAlmostEqual(initial["challenger"]["metrics"]["1"]["judged_fraction"], .5)
        self.assertAlmostEqual(initial["baseline"]["metrics"]["1"]["ndcg"], 1)
        self.assertAlmostEqual(expanded["baseline"]["metrics"]["1"]["ndcg"], 4 / 7)
        for cutoff in ("1", "2"):
            self.assertAlmostEqual(expanded["challenger"]["metrics"][cutoff]["ndcg"], 1)
            self.assertAlmostEqual(expanded["challenger"]["metrics"][cutoff]["judged_fraction"], 1)
            self.assertLess(initial["paired_challenger_minus_baseline"][cutoff]["ndcg"]["mean_delta"], 0)
            self.assertGreater(expanded["paired_challenger_minus_baseline"][cutoff]["ndcg"]["mean_delta"], 0)
