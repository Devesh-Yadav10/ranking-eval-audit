# Contributing

Try the audit on a single-target ranking run. Compare full-cohort Recall@K with the score you get after restricting the cohort to retrieved targets. If the audit helped you explain a discrepancy or exposed a missing diagnostic, share your experience in [Discussions](https://github.com/eihabelradie/ranking-eval-audit/discussions).

For a bug report, include the command, Python version, expected and actual results, and the smallest synthetic CSVs that reproduce the problem. Replace any customer IDs, personal data, or proprietary feature values with synthetic data before posting.

For a change to metric semantics or input formats, start with an issue that explains the use case and provides a tiny example with expected output. For a fix, open a pull request and add a regression test when the behavior can be reproduced.

```sh
python3 -m unittest discover -s tests -v
```
