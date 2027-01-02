import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ranking_eval_audit import rows


class EncodingTest(unittest.TestCase):
    def test_bad_bytes_identify_the_source(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "baseline.csv"
            path.write_bytes(b"query_id\nq1\n\xff")
            with self.assertRaises(ValueError) as caught:
                list(rows(path, ("query_id",)))
            self.assertIn(str(path), str(caught.exception))
            self.assertIsInstance(caught.exception.__cause__, UnicodeDecodeError)
