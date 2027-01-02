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

## Check the exact decision-time boundary across timezone offsets

Use the same queries and candidate rankings with
`examples/point-in-time/boundary-features.csv`. Both source events occurred at
`2026-01-01T03:00:00-08:00` (11:00 UTC), before the decision at
`2026-01-01T12:00:00Z`. Their availability differs by one second:

| Query / feature | Available at | UTC equivalent | Timing verdict |
| --- | --- | --- | --- |
| q1 / category_views | `2026-01-01T04:00:00-08:00` | `12:00:00Z` | On time (equal to decision) |
| q2 / cart_snapshot | `2026-01-01T04:00:01-08:00` | `12:00:01Z` | Late |

Run from the repository root:

```sh
python3 ranking_eval_audit.py examples/point-in-time/queries.csv \
  examples/point-in-time/candidates.csv \
  --features examples/point-in-time/boundary-features.csv --k 1 2
```

Expect the same `feature_timing` section shown above: two checked rows, two
queries with observations, and exactly one finding for `q2` /
`cart_snapshot` with `available_after_decision`. Equality is on time;
only availability strictly after the decision is late.

Compare normalized instants, not local clock readings or timestamp strings:
04:00 at a -08:00 offset is 12:00 UTC, not eight hours before the decision.
An old source event alone cannot prove that its feature data was available
to the ranking system. As before, `q3` has no observation and is not
certified as on time by the absence of a finding.
