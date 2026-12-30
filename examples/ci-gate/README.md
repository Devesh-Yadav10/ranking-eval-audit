# Small CI gate for retrieval and ranking

This example checks a graded paired audit report without changing the production CLI or the repository CI configuration. It uses only the Python standard library.

It reads two metrics and compares each against an explicit threshold with a small tolerance (`--tolerance`, default `1e-9`):

- **Retrieval**: `challenger.mean_candidate_recall - baseline.mean_candidate_recall` (`--min-retrieval-delta`).
- **Ranking**: `paired_challenger_minus_baseline.<k>.ndcg.mean_delta` (`--min-ndcg-delta`).

A missing, null, or non-finite metric prints `error: ...` and exits `2`. When one or both checks fail, the report names the failing check and exits `1`. On success it exits `0`.

The thresholds here are example policy choices for this synthetic dataset, not universal release criteria. An approximate interval in the audit report is not a release decision by itself.

## Passing run (exit 0)

Generate the bundled graded report and check retrieval at or above `-0.01` and paired nDCG@1 delta at or above `0.1`:

```sh
python3 ranking_eval_audit.py examples/graded/queries.csv examples/graded/challenger.csv \
  --judgments examples/graded/judgments.csv --baseline examples/graded/baseline.csv --k 1 2 5 \
  | python3 examples/ci-gate/check.py --k 1 --min-retrieval-delta -0.01 --min-ndcg-delta 0.1
echo $?  # 0
```

Output:

```text
PASS Retrieval: challenger - baseline mean candidate recall = 0 (minimum -0.01, tolerance 1e-09)
PASS Ranking: paired mean nDCG@1 delta = 0.333333 (minimum 0.1, tolerance 1e-09)
```

## Failing run (exit 1)

Use the alternative baseline with the same thresholds. It retrieves a positive for `q3` and ranks the higher-grade result first for `q1`. The challenger still passes the retrieval check, but its nDCG@1 advantage disappears.

```sh
python3 ranking_eval_audit.py examples/graded/queries.csv examples/graded/challenger.csv \
  --judgments examples/graded/judgments.csv --baseline examples/ci-gate/baseline-alternative.csv --k 1 2 5 \
  | python3 examples/ci-gate/check.py --k 1 --min-retrieval-delta -0.01 --min-ndcg-delta 0.1
echo $?  # 1
```

Output:

```text
PASS Retrieval: challenger - baseline mean candidate recall = 0.166667 (minimum -0.01, tolerance 1e-09)
FAIL Ranking: paired mean nDCG@1 delta = 0 (minimum 0.1, tolerance 1e-09)
```

Raise `--min-retrieval-delta` to `0.01` in the original passing run to see retrieval fail while ranking passes.

## Missing or null metric (exit 2)

To see the null metric error, feed a report with a null `mean_candidate_recall`:

```sh
python3 - <<'PY' | python3 examples/ci-gate/check.py --k 1 --min-retrieval-delta -0.01 --min-ndcg-delta 0.1
import json, subprocess, sys
cmd = [sys.executable, "ranking_eval_audit.py", "examples/graded/queries.csv",
       "examples/graded/challenger.csv", "--judgments", "examples/graded/judgments.csv",
       "--baseline", "examples/graded/baseline.csv", "--k", "1", "2", "5"]
report = json.loads(subprocess.check_output(cmd))
report["challenger"]["mean_candidate_recall"] = None
print(json.dumps(report))
PY
echo $?  # 2
```

Output:

```text
error: null metric challenger.mean_candidate_recall
```
