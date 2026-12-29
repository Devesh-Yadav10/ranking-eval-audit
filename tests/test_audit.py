import tempfile
import unittest
from pathlib import Path

from ranking_eval_audit import audit


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class RankingAuditTests(unittest.TestCase):
    def test_missing_candidates_stay_in_the_full_cohort(self):
        result = audit(EXAMPLES / "queries.csv", EXAMPLES / "candidates.csv", [1, 2])
        self.assertEqual(result["candidate_coverage"], 0.5)
        self.assertEqual(result["missing_target_query_ids"], ["q3", "q4"])
        self.assertEqual(result["empty_candidate_query_ids"], ["q4"])
        self.assertEqual(result["all_queries"]["1"]["recall"], 0.25)
        self.assertEqual(result["all_queries"]["2"]["recall"], 0.5)
        self.assertEqual(result["retrievable_queries_only"]["2"]["recall"], 1)
        self.assertEqual(result["all_queries"]["2"]["mrr"], 0.375)
        self.assertAlmostEqual(result["all_queries"]["2"]["ndcg"], 0.4077324384)

    def test_empty_retrievable_subset_has_no_conditional_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            candidates = Path(directory) / "candidates.csv"
            candidates.write_text("query_id,item_id,score\n", encoding="utf-8")
            result = audit(EXAMPLES / "queries.csv", candidates, [10])
        self.assertEqual(result["all_queries"]["10"]["recall"], 0)
        self.assertIsNone(result["retrievable_queries_only"])

    def test_late_event_and_late_availability_are_distinct(self):
        result = audit(
            EXAMPLES / "queries.csv", EXAMPLES / "candidates.csv", [2],
            EXAMPLES / "features.csv",
        )
        timing = result["feature_timing"]
        self.assertEqual(timing["rows_checked"], 3)
        self.assertEqual(timing["queries_with_feature_rows"], 3)
        self.assertEqual(timing["findings"], [
            {
                "query_id": "q2",
                "feature": "cart_snapshot",
                "violations": ["available_after_decision"],
            },
            {
                "query_id": "q3",
                "feature": "receipt_item",
                "violations": ["event_after_decision", "available_after_decision"],
            },
        ])

    def test_equal_instants_in_different_timezones_are_on_time(self):
        with tempfile.TemporaryDirectory() as directory:
            features = Path(directory) / "features.csv"
            features.write_text(
                "query_id,feature,event_at,available_at\n"
                "q1,views,2026-01-01T04:00:00-08:00,2026-01-01T13:00:00+01:00\n",
                encoding="utf-8",
            )
            result = audit(EXAMPLES / "queries.csv", EXAMPLES / "candidates.csv", [1], features)
        self.assertEqual(result["feature_timing"]["rows_checked"], 1)
        self.assertEqual(result["feature_timing"]["findings"], [])

    def test_duplicate_candidates_fail_instead_of_changing_rank(self):
        with tempfile.TemporaryDirectory() as directory:
            candidates = Path(directory) / "candidates.csv"
            candidates.write_text("query_id,item_id,score\nq1,b,1\nq1,b,2\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate candidate"):
                audit(EXAMPLES / "queries.csv", candidates, [1])

    def test_nonfinite_scores_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            candidates = Path(directory) / "candidates.csv"
            candidates.write_text("query_id,item_id,score\nq1,b,nan\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "score must be finite"):
                audit(EXAMPLES / "queries.csv", candidates, [1])

    def test_serving_rank_breaks_score_ties_at_the_top_1_cutoff(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queries = root / "queries.csv"
            queries.write_text(
                "query_id,decision_at,relevant_item_id\n"
                "q1,2026-01-01T00:00:00Z,target\n",
                encoding="utf-8",
            )
            ranked = root / "ranked.csv"
            ranked.write_text(
                "query_id,item_id,score,serving_rank\n"
                "q1,alpha,1.0,2\nq1,target,1.0,1\n",
                encoding="utf-8",
            )
            without = root / "without_serving_rank.csv"
            without.write_text(
                "query_id,item_id,score\nq1,alpha,1.0\nq1,target,1.0\n",
                encoding="utf-8",
            )
            with_rank = audit(queries, ranked, [1])
            without_rank = audit(queries, without, [1])
        self.assertEqual(with_rank["all_queries"]["1"]["recall"], 1)
        self.assertEqual(without_rank["all_queries"]["1"]["recall"], 0)

    def test_serving_rank_can_keep_target_out_of_the_top_1(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queries = root / "queries.csv"
            queries.write_text(
                "query_id,decision_at,relevant_item_id\n"
                "q1,2026-01-01T00:00:00Z,alpha\n",
                encoding="utf-8",
            )
            ranked = root / "ranked.csv"
            ranked.write_text(
                "query_id,item_id,score,serving_rank\n"
                "q1,alpha,1.0,2\nq1,zeta,1.0,1\n",
                encoding="utf-8",
            )
            without = root / "without_serving_rank.csv"
            without.write_text(
                "query_id,item_id,score\nq1,alpha,1.0\nq1,zeta,1.0\n",
                encoding="utf-8",
            )
            with_rank = audit(queries, ranked, [1])
            without_rank = audit(queries, without, [1])
        self.assertEqual(with_rank["all_queries"]["1"]["recall"], 0)
        self.assertEqual(without_rank["all_queries"]["1"]["recall"], 1)

    def test_serving_rank_must_be_positive_and_unique_within_a_query(self):
        cases = [
            ("q1,alpha,1.0,0\n", 2, "serving_rank must be a positive integer"),
            ("q1,alpha,1.0,-1\n", 2, "serving_rank must be a positive integer"),
            ("q1,alpha,1.0,first\n", 2, "serving_rank must be a positive integer"),
            ("q1,alpha,1.0,1.5\n", 2, "serving_rank must be a positive integer"),
            ("q1,alpha,1.0,\n", 2, "serving_rank is missing"),
            (
                "q1,alpha,1.0,1\nq1,beta,0.5,1\n",
                3,
                "duplicate serving_rank 1 for query 'q1'",
            ),
        ]
        for data, line, message in cases:
            with self.subTest(message=message, data=data), tempfile.TemporaryDirectory() as directory:
                candidates = Path(directory) / "candidates.csv"
                candidates.write_text(
                    "query_id,item_id,score,serving_rank\n" + data, encoding="utf-8"
                )
                with self.assertRaisesRegex(ValueError, message) as caught:
                    audit(EXAMPLES / "queries.csv", candidates, [1])
                self.assertIn(f"candidates.csv:{line}", str(caught.exception))

    def test_same_serving_rank_in_different_queries_is_allowed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queries = root / "queries.csv"
            queries.write_text(
                "query_id,decision_at,relevant_item_id\n"
                "q1,2026-01-01T00:00:00Z,alpha\n"
                "q2,2026-01-01T00:00:00Z,alpha\n",
                encoding="utf-8",
            )
            candidates = root / "candidates.csv"
            candidates.write_text(
                "query_id,item_id,score,serving_rank\n"
                "q1,alpha,1.0,1\nq1,beta,1.0,2\n"
                "q2,alpha,1.0,1\nq2,beta,1.0,2\n",
                encoding="utf-8",
            )
            result = audit(queries, candidates, [1])
        self.assertEqual(result["all_queries"]["1"]["recall"], 1)
