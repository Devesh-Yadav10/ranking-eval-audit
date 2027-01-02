import csv
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "vespa-export"
EXPORTER = EXAMPLE / "export.py"
PYTHON = [sys.executable, "-I", "-B", "-S"]


def run_export(queries, responses, output):
    return subprocess.run(
        [*PYTHON, EXPORTER, queries, responses, output],
        capture_output=True, text=True,
    )


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


class VespaExportTest(unittest.TestCase):
    def test_paired_fixture_retains_serving_order_and_zero_hits(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            queries = EXAMPLE / "queries.csv"
            for arm in ("baseline", "challenger"):
                output = work / f"{arm}.csv"
                result = run_export(queries, EXAMPLE / arm, output)
                self.assertEqual(result.returncode, 0, result.stderr)
                rows = read_csv(output)
                self.assertEqual([r["query_id"] for r in rows], ["q1"] * 3)
                self.assertEqual([r["serving_rank"] for r in rows], ["1", "2", "3"])
                self.assertEqual([r["score"] for r in rows], ["1.0"] * 3)
                self.assertEqual([r["item_id"].rsplit("::", 1)[1] for r in rows],
                                 ["a", "b", "z"] if arm == "baseline" else ["a", "z", "b"])
            pairs = work / "pairs.csv"
            command = [*PYTHON, ROOT / "ranking_eval_audit.py", queries, work / "challenger.csv",
                       "--baseline", work / "baseline.csv", "--k", "2", "3"]
            report = json.loads(subprocess.check_output([
                *command, "--judgments", EXAMPLE / "judgments.csv", "--per-query-csv", pairs,
            ]))
            self.assertEqual(report["cohort"]["input_queries"], 2)
            self.assertEqual(report["cohort"]["metric_queries"], 1)
            self.assertEqual(report["cohort"]["queries_with_zero_positive_judgments"], ["q2"])
            old, new = report["baseline"], report["challenger"]
            self.assertEqual([r["mean_candidate_recall"] for r in (old, new)], [1, 1])
            self.assertEqual([r["metrics"]["2"]["recall"] for r in (old, new)], [0, 1])
            self.assertEqual([r["metrics"]["2"]["judged_fraction"] for r in (old, new)], [1, 1])
            self.assertAlmostEqual(old["metrics"]["3"]["ndcg"], 0.5)
            self.assertAlmostEqual(new["metrics"]["3"]["ndcg"], 1 / math.log2(3))
            self.assertAlmostEqual(float(read_csv(pairs)[0]["delta_ndcg"]), 1 / math.log2(3))

            # If independent judgments instead establish a relevant item for q2,
            # the same successful zero-hit response is a retrieval miss, not a dropped query.
            positive = work / "independent-positive-judgments.csv"
            positive.write_text((EXAMPLE / "judgments.csv").read_text(encoding="utf-8")
                                .replace("q2,id:demo:product::y,0", "q2,id:demo:product::y,1"), encoding="utf-8")
            report = json.loads(subprocess.check_output([*command, "--judgments", positive]))
            self.assertEqual(report["cohort"]["metric_queries"], 2)
            old, new = report["baseline"], report["challenger"]
            self.assertEqual([r["empty_candidate_query_ids"] for r in (old, new)], [["q2"], ["q2"]])
            self.assertEqual([r["mean_candidate_recall"] for r in (old, new)], [0.5, 0.5])
            self.assertEqual([r["metrics"]["2"]["recall"] for r in (old, new)], [0, 0.5])

    def test_incomplete_fixture_does_not_write_output(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "candidates.csv"
            result = run_export(EXAMPLE / "queries.csv", EXAMPLE / "incomplete", output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("q2.json", result.stderr)
            self.assertFalse(output.exists())

    def test_rejects_bad_json_and_partial_or_unsuitable_results(self):
        clean = json.loads((EXAMPLE / "baseline" / "q1.json").read_text(encoding="utf-8"))
        variants = {
            "errors": {"errors": [{"code": 12, "summary": "Synthetic timeout"}]},
            "singular error": {"error": "Synthetic timeout"},
            "contradictory zero count": {"fields": {"totalCount": 0}},
            "coverage absent": {"coverage": None},
            "coverage low": {"coverage": dict(clean["root"]["coverage"], coverage=99)},
            "not full": {"coverage": dict(clean["root"]["coverage"], full=False)},
            "degraded": {"coverage": dict(clean["root"]["coverage"], degraded={"timeout": True})},
            "partial sources": {"coverage": dict(clean["root"]["coverage"], resultsFull=0)},
            "invalid relevance": {"children": [{"id": "a", "relevance": "NaN"}]},
            "unsorted scores": {"children": [{"id": "a", "relevance": 1}, {"id": "b", "relevance": 2}]},
            "duplicate ID": {"children": [{"id": "a", "relevance": 1}, {"id": "a", "relevance": 1}]},
            "grouping": {"children": [{"id": "group", "relevance": 1, "children": []}]},
            "child errors": {"children": [{"id": "a", "relevance": 1, "errors": [{"code": 12}]}]},
            "nonfinite": {"children": [{"id": "a", "relevance": float("nan")}]},
            "boolean score": {"children": [{"id": "a", "relevance": True}]},
            "ambiguous ID": {"children": [{"id": " a ", "relevance": 1}]},
            "no children but hits": {"children": None},
        }
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            queries = work / "queries.csv"
            queries.write_text("query_id,decision_at\nq1,2026-01-01T12:00:00Z\n", encoding="utf-8")
            output = work / "candidates.csv"
            path = work / "q1.json"
            for name, patch in variants.items():
                with self.subTest(name=name):
                    path.write_text(json.dumps({"root": {**clean["root"], **patch}}), encoding="utf-8")
                    result = run_export(queries, work, output)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("q1.json", result.stderr)
                    self.assertFalse(output.exists())
            for invalid in ('{"root":', '{"root": {}, "root": {}}',
                            json.dumps({**clean, "error": "Synthetic timeout"})):
                with self.subTest(invalid=invalid):
                    path.write_text(invalid, encoding="utf-8")
                    result = run_export(queries, work, output)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("q1.json", result.stderr)
                    self.assertFalse(output.exists())

    def test_preserves_existing_output_and_requires_each_cohort_response(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            output = work / "candidates.csv"
            output.write_bytes(b"previous export\n")
            result = run_export(EXAMPLE / "queries.csv", EXAMPLE / "baseline", output)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output.read_bytes(), b"previous export\n")
            missing_output = work / "new.csv"
            (work / "q1.json").write_bytes((EXAMPLE / "baseline" / "q1.json").read_bytes())
            result = run_export(EXAMPLE / "queries.csv", work, missing_output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("q2.json", result.stderr)
            self.assertFalse(missing_output.exists())
