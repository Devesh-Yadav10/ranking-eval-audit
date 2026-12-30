import math
import tempfile
import unittest
from pathlib import Path

from ranking_eval_audit import audit_graded


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "graded"


class GradedAuditTests(unittest.TestCase):
    def test_serving_rank_applies_to_both_runs_without_overriding_score(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            judgments = root / "judgments.csv"
            judgments.write_text("query_id,item_id,relevance\nq1,z,3\nq2,z,2\n", encoding="utf-8")
            challenger = root / "challenger.csv"
            challenger.write_text(
                "query_id,item_id,score,serving_rank\n"
                "q1,a,1,1\nq1,z,1,2\nq2,a,1,1\nq2,z,2,2\n",
                encoding="utf-8",
            )
            baseline = root / "baseline.csv"
            baseline.write_text(
                "query_id,item_id,score,serving_rank\n"
                "q1,a,1,2\nq1,z,1,1\nq2,a,1,1\nq2,z,2,2\n",
                encoding="utf-8",
            )
            report = audit_graded(
                EXAMPLE / "queries.csv", challenger, judgments, [1], baseline_path=baseline,
            )
        self.assertEqual(report["challenger"]["metrics"]["1"]["recall"], 0.5)
        self.assertEqual(report["baseline"]["metrics"]["1"]["recall"], 1.0)
        delta = report["paired_challenger_minus_baseline"]["1"]["recall"]
        self.assertEqual(delta["regressed_queries"], 1)

    def test_paired_comparison_penalizes_retrieval_misses_and_preserves_cohort(self):
        report = audit_graded(
            EXAMPLE / "queries.csv", EXAMPLE / "challenger.csv", EXAMPLE / "judgments.csv",
            [1, 2, 10**6], baseline_path=EXAMPLE / "baseline.csv",
        )
        self.assertEqual(report["cohort"], {
            "input_queries": 5,
            "metric_queries": 3,
            "queries_without_judgments": ["q5"],
            "queries_with_zero_positive_judgments": ["q4"],
        })
        challenger = report["challenger"]
        baseline = report["baseline"]
        self.assertEqual(challenger["no_relevant_candidate_query_ids"], ["q2"])
        self.assertEqual(baseline["empty_candidate_query_ids"], ["q3"])
        self.assertAlmostEqual(challenger["candidate_hit_rate"], 2 / 3)
        self.assertAlmostEqual(challenger["mean_candidate_recall"], 2 / 3)
        self.assertAlmostEqual(challenger["metrics"]["1"]["recall"], 0.5)
        self.assertAlmostEqual(challenger["metrics"]["2"]["mrr"], 2 / 3)
        ideal_q1 = 7 + 1 / math.log2(3)
        self.assertAlmostEqual(challenger["metrics"]["2"]["ndcg"], (7 / ideal_q1 + 1) / 3)
        self.assertAlmostEqual(baseline["metrics"]["2"]["ndcg"], (1 / math.log2(3) / ideal_q1 + 1) / 3)
        self.assertEqual(challenger["metrics"]["2"]["returned_items"], 4)
        self.assertEqual(challenger["metrics"]["2"]["judged_items"], 2)
        self.assertAlmostEqual(challenger["metrics"]["1000000"]["recall"], 2 / 3)
        delta = report["paired_challenger_minus_baseline"]["1"]["recall"]
        self.assertAlmostEqual(delta["mean_delta"], 1 / 6)
        self.assertEqual((delta["improved_queries"], delta["regressed_queries"]), (2, 1))
        lower, upper = delta["ci95_normal"]
        self.assertLess(lower, 0)
        self.assertGreater(upper, 0)

    def test_zero_positive_queries_never_become_confirmed_misses(self):
        with tempfile.TemporaryDirectory() as directory:
            judgments = Path(directory) / "judgments.csv"
            judgments.write_text("query_id,item_id,relevance\nq4,n,0\n", encoding="utf-8")
            report = audit_graded(
                EXAMPLE / "queries.csv", EXAMPLE / "challenger.csv", judgments, [5],
            )
        self.assertEqual(report["cohort"]["metric_queries"], 0)
        self.assertIsNone(report["challenger"]["metrics"]["5"]["ndcg"])
        self.assertEqual(report["challenger"]["no_relevant_candidate_query_ids"], [])

    def test_partial_retrieval_and_single_query_uncertainty(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            judgments = data / "judgments.csv"
            judgments.write_text(
                "query_id,item_id,relevance\nq1,a,3\nq1,missing,1\n", encoding="utf-8",
            )
            report = audit_graded(
                EXAMPLE / "queries.csv", EXAMPLE / "challenger.csv", judgments, [2],
                baseline_path=EXAMPLE / "baseline.csv",
            )
        self.assertEqual(report["challenger"]["candidate_hit_rate"], 1)
        self.assertEqual(report["challenger"]["mean_candidate_recall"], 0.5)
        self.assertIsNone(report["paired_challenger_minus_baseline"]["2"]["recall"]["ci95_normal"])

    def test_duplicate_or_malformed_judgments_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            judgments = Path(directory) / "judgments.csv"
            for content, error in [
                ("q1,a,1\nq1,a,0\n", "duplicate judgment"),
                ("q1,a,-1\n", "relevance must be an integer"),
                ("q1,a,3,unexpected\n", "more fields than the header"),
                ("unknown,a,1\n", "unknown query"),
            ]:
                with self.subTest(content=content):
                    judgments.write_text(
                        "query_id,item_id,relevance\n" + content, encoding="utf-8",
                    )
                    with self.assertRaisesRegex(ValueError, error):
                        audit_graded(EXAMPLE / "queries.csv", EXAMPLE / "challenger.csv", judgments, [1])
