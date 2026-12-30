# Point-in-time features and missing observations

This local synthetic example shows what the CLI can and cannot tell you about feature availability. No packages, credentials, or external services are needed.

Three queries share a decision time of `2026-01-01T12:00:00Z`:

- `q1` has an on-time `category_views` observation (`available_at` 11:10, before the decision).
- `q2` has a `cart_snapshot` event from 11:58, but its data only arrived at 12:03 — after the decision. That is a backfilled (late) feature.
- `q3` has no rows in `features.csv` at all.

Run the existing CLI:

```sh
python3 ranking_eval_audit.py examples/point-in-time/queries.csv \
  examples/point-in-time/candidates.csv \
  --features examples/point-in-time/features.csv --k 1 2
```

The relevant `feature_timing` section is:

```json
"feature_timing": {
  "rows_checked": 2,
  "queries_with_feature_rows": 2,
  "findings": [
    {
      "query_id": "q2",
      "feature": "cart_snapshot",
      "violations": ["available_after_decision"]
    }
  ]
}
```

`rows_checked` counts the feature rows supplied (2), not the number of queries (3). `queries_with_feature_rows` is 2. The CLI flags `q2` with `available_after_decision`; it does not emit a finding for `q3`, because there is no row to check. **No findings is not the same as complete coverage.** Timing checks depend on the observations you supply.

## Compare coverage with a feature manifest

`examples/point-in-time/feature-manifest.csv` lists the feature expected for each query:

```csv
query_id,feature
q1,category_views
q2,cart_snapshot
q3,price_tier
```

Compare the manifest (or the export that produced `features.csv`) against `queries_with_feature_rows` and the `(query_id, feature)` pairs in `features.csv`:

- `q1` / `category_views`: present and on time.
- `q2` / `cart_snapshot`: present, but late (`available_after_decision`).
- `q3` / `price_tier`: expected in the manifest but absent from `features.csv` — a coverage gap, not a clean query.

Do this check before treating a feature-timing section with no findings as a pass. A query with zero observations is invisible to the timing checker unless you compare coverage against the manifest or export.

The candidate and metric sections are unchanged by this example; the point is the timing findings and coverage counts. All inputs are synthetic.
