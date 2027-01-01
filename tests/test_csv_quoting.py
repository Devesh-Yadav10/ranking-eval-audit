import csv
import tempfile
import unittest
from pathlib import Path

from ranking_eval_audit import rows


class QuotedFieldsTest(unittest.TestCase):
    def test_truncated_last_score_is_not_a_valid_candidate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "candidates.csv"
            columns = ("query_id", "item_id", "score")
            path.write_text('query_id,item_id,score\nq1,a,"0.9', encoding="utf-8")
            with self.assertRaises(csv.Error):
                list(rows(path, columns))

            path.write_text('query_id,item_id,score\nq1,"a, b","0.9"\n', encoding="utf-8")
            self.assertEqual(list(rows(path, columns))[0][1]["item_id"], "a, b")
