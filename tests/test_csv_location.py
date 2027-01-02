import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import csv

from ranking_eval_audit import rows


class SourceTest(unittest.TestCase):
    def test_bad_header_and_record_name_the_input(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "challenger.csv"
            for data in ('"broken', 'query_id\n"broken'):
                with self.subTest(data=data):
                    path.write_text(data, encoding="utf-8")
                    with self.assertRaises(csv.Error) as caught:
                        list(rows(path, ("query_id",)))
                    self.assertIn(str(path), str(caught.exception))
                    self.assertIsInstance(caught.exception.__cause__, csv.Error)
