import csv
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ranking_eval_audit import audit_graded


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "graded"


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


class PerQueryExportTests(unittest.TestCase):
    def test_per_query_export_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            candidates = Path(directory) / "candidates.csv"
            original = (EXAMPLE / "challenger.csv").read_bytes()
            candidates.write_bytes(original)
            with self.assertRaises(FileExistsError):
                audit_graded(
                    EXAMPLE / "queries.csv", candidates, EXAMPLE / "judgments.csv", [1],
                    per_query_path=candidates,
                )
            self.assertEqual(candidates.read_bytes(), original)

    def export(self, cutoffs, baseline_path=None):
        """Return the header and rows of the CSV, after checking that the report did not change."""
        inputs = (EXAMPLE / "queries.csv", EXAMPLE / "challenger.csv", EXAMPLE / "judgments.csv", cutoffs)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "per-query.csv"
            report = audit_graded(*inputs, baseline_path=baseline_path, per_query_path=path)
            with path.open(encoding="utf-8", newline="") as source:
                header, *rows = csv.reader(source)
        self.assertEqual(report, audit_graded(*inputs, baseline_path=baseline_path))
        return header, [(row[0], int(row[1]), [float(value) for value in row[2:]]) for row in rows]

    def assert_scores(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for value, wanted in zip(actual, expected):
            self.assertAlmostEqual(value, wanted)

    def test_single_run_rows_follow_cohort_then_cutoff_and_keep_misses(self):
        header, rows = self.export([2, 1])
        self.assertEqual(header, ["query_id", "k", "challenger_recall", "challenger_mrr", "challenger_ndcg"])
        # q4 has only a grade-0 judgment and q5 has none, so neither is a metric query.
        self.assertEqual([row[:2] for row in rows], [
            ("q1", 1), ("q1", 2), ("q2", 1), ("q2", 2), ("q3", 1), ("q3", 2),
        ])
        self.assert_scores(rows[1][2], [0.5, 1, 7 / (7 + 1 / math.log2(3))])
        self.assertEqual(rows[2][2], [0, 0, 0])
        self.assertEqual(rows[3][2], [0, 0, 0])

    def test_paired_rows_report_challenger_minus_baseline(self):
        header, rows = self.export([2], baseline_path=EXAMPLE / "baseline.csv")
        self.assertEqual(header, [
            "query_id", "k",
            "challenger_recall", "challenger_mrr", "challenger_ndcg",
            "baseline_recall", "baseline_mrr", "baseline_ndcg",
            "delta_recall", "delta_mrr", "delta_ndcg",
        ])
        ideal_q1 = 7 + 1 / math.log2(3)
        challenger_ndcg, baseline_ndcg = 7 / ideal_q1, 1 / math.log2(3) / ideal_q1
        self.assertEqual([row[:2] for row in rows], [("q1", 2), ("q2", 2), ("q3", 2)])
        self.assert_scores(rows[0][2], [
            0.5, 1, challenger_ndcg, 0.5, 0.5, baseline_ndcg, 0, 0.5, challenger_ndcg - baseline_ndcg,
        ])
        self.assertEqual(rows[1][2], [0, 0, 0, 1, 1, 1, -1, -1, -1])
        self.assertEqual(rows[2][2], [1, 1, 1, 0, 0, 0, 1, 1, 1])

    def test_command_line_writes_csv_and_requires_judgments(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "per-query.csv"
            command = [
                sys.executable, str(ROOT / "ranking_eval_audit.py"),
                str(EXAMPLE / "queries.csv"), str(EXAMPLE / "challenger.csv"), "--k", "1",
            ]
            graded = command + ["--judgments", str(EXAMPLE / "judgments.csv")]
            plain = subprocess.run(graded, capture_output=True, text=True, check=True)
            exported = subprocess.run(
                graded + ["--per-query-csv", str(path)], capture_output=True, text=True, check=True,
            )
            self.assertEqual(exported.stdout, plain.stdout)
            self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 4)
            path.unlink()
            rejected = subprocess.run(
                command + ["--per-query-csv", str(path)], capture_output=True, text=True,
            )
            self.assertEqual(rejected.returncode, 2)
            self.assertIn("--per-query-csv requires --judgments", rejected.stderr)
            self.assertFalse(path.exists())
