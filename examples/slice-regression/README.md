# Find a query-slice regression hidden by an aggregate win

This local synthetic example shows why a predefined slice should be audited separately. All inputs are made up; the production CLI is unchanged.

The cohort is defined **before** looking at results: `cohort.csv` marks `q1, q2` as `head` and `q3, q4` as `tail`. Judgments are identical across every comparison; for each query there is one high-grade positive (grade 3) and one lower-grade positive (grade 1).

- `baseline.csv` ranks the grade-1 item first on `q1, q2` (the grade-3 item is second), and the grade-3 item first on `q3, q4`.
- `challenger.csv` puts the grade-3 item first on `q1, q2`, leaves `q3` unchanged, but drops the grade-3 item from `q4`'s candidate pool and puts an unjudged item first, hurting `tail`.

## Aggregate result

```sh
python3 ranking_eval_audit.py examples/slice-regression/queries.csv \
  examples/slice-regression/challenger.csv \
  --judgments examples/slice-regression/judgments.csv \
  --baseline examples/slice-regression/baseline.csv --k 2
```

`paired_challenger_minus_baseline["2"].ndcg.mean_delta` = **+0.039786157053892296**. The aggregate nDCG@2 improves, so a headline check would pass.

## Make slice-specific copies

The existing CLI has no slice flag. Copy the cohort and judgments once per slice, and copy the candidate rows for each arm and slice (keeping the `query_id,decision_at`, `query_id,item_id,relevance`, and `query_id,item_id,score` headers). Both arms in a slice read the same `<slice>-queries.csv` and `<slice>-judgments.csv` files; only the candidate files differ:

```sh
python3 - <<'PY'
import csv, pathlib
base = pathlib.Path("examples/slice-regression")
cohort = list(csv.DictReader((base / "cohort.csv").open()))
judgments = list(csv.DictReader((base / "judgments.csv").open()))
for name in ("baseline", "challenger"):
    rows = list(csv.DictReader((base / f"{name}.csv").open()))
    for slice_name in ("head", "tail"):
        ids = {r["query_id"] for r in cohort if r["slice"] == slice_name}
        for path, data, cols in (
            (base / f"{slice_name}-queries.csv", cohort, ["query_id", "decision_at"]),
            (base / f"{slice_name}-judgments.csv", judgments, ["query_id", "item_id", "relevance"]),
            (base / f"{name}-{slice_name}-candidates.csv", rows, ["query_id", "item_id", "score"]),
        ):
            with path.open("w", newline="", encoding="utf-8") as out:
                writer = csv.DictWriter(out, fieldnames=cols, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(r for r in data if r["query_id"] in ids)
PY
```

The prepared `head-queries.csv`, `head-judgments.csv`, `tail-queries.csv`, `tail-judgments.csv`, and `*-head-candidates.csv` / `*-tail-candidates.csv` files are included so you can run the CLI directly without generating them.

## Head slice (improves)

```sh
python3 ranking_eval_audit.py examples/slice-regression/head-queries.csv \
  examples/slice-regression/challenger-head-candidates.csv \
  --judgments examples/slice-regression/head-judgments.csv \
  --baseline examples/slice-regression/baseline-head-candidates.csv --k 2
```

`paired_challenger_minus_baseline["2"].ndcg.mean_delta` = **+0.2901902586031345** (2 improved queries, 0 regressed).

## Tail slice (regresses)

```sh
python3 ranking_eval_audit.py examples/slice-regression/tail-queries.csv \
  examples/slice-regression/challenger-tail-candidates.csv \
  --judgments examples/slice-regression/tail-judgments.csv \
  --baseline examples/slice-regression/baseline-tail-candidates.csv --k 2
```

`paired_challenger_minus_baseline["2"].ndcg.mean_delta` = **-0.21061794449534993** (0 improved, 1 regressed), and `challenger.mean_candidate_recall` falls from 1.0 to 0.75.

Since both slices have two metric queries, the mean deltas average back to `(+0.2901902586 - 0.2106179445) / 2 = +0.0397861571`, matching the aggregate result.

## Choose the slice before inspecting results

Define head vs. tail (or cold-start vs. established, locale, language, device, etc.) from product knowledge or a pre-registered cohort annotation, **before** running the audit. Picking a slice after seeing which queries regressed turns the slice check into selection on the test set, and the approximate 95% intervals here are wide because only two queries are in each slice. The worked example demonstrates the mechanism, not a release decision.
