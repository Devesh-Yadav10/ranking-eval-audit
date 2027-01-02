# When the test count stays the same

Run `python3 -m unittest discover -s tests -v` from the repository root in each checkout. Keep the same Python version, discovery root and default `test*.py` pattern. Compare only successful discovery runs. An import error can otherwise look like a removed test.

The reports below model two tests from the same discovery scope. They are synthetic inventories, not pass/fail results. To regenerate them in an empty temporary directory, run the following with Python 3.

```sh
python3 - <<'PY'
from xml.etree import ElementTree as ET

for run, name in [
    ("before", "test_missing_candidates_stay_in_the_full_cohort"),
    ("after", "test_synthetic_replacement"),
]:
    suite = ET.Element("testsuite", name="audit", tests="2")
    for method in ("test_synthetic_control", name):
        ET.SubElement(suite, "testcase", classname="test_audit.RankingAuditTests", name=method)
    ET.ElementTree(suite).write(run + ".xml", encoding="utf-8")
PY
```

Use the module and class from `TestCase.id()` as the classname and the final method component as the name. Keep the control ID unchanged across both runs. Only the second method differs here. The real full-cohort regression checks that queries whose targets were never retrieved still contribute to the denominator.

With the optional [SuiteSentry CLI](https://github.com/Devesh-Yadav10/SuiteSentry) installed separately, run `suitesentry before.xml after.xml --report-only --json`. The command exits successfully and reports these values (JSON reformatted).

```json
{"baseline":2,"current":2,"missing":[{"classname":"test_audit.RankingAuditTests","name":"test_missing_candidates_stay_in_the_full_cohort"}],"newly_skipped":[],"added":[{"classname":"test_audit.RankingAuditTests","name":"test_synthetic_replacement"}],"mixed":[]}
```

Both counts are two. Review the missing ID to determine whether the test was renamed or its coverage was lost. This example runs independently of the project's CI.
