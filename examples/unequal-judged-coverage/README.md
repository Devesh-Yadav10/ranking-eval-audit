# Judged coverage when queries return unequal numbers of hits

In this synthetic example, both queries have one known positive. At K=3,
`q-short` returns just its judged positive. `q-long` returns three unjudged
items and misses its known positive, but remains in the metric cohort.

Run from the repository root:

```sh
python3 ranking_eval_audit.py examples/unequal-judged-coverage/queries.csv \
  examples/unequal-judged-coverage/candidates.csv \
  --judgments examples/unequal-judged-coverage/judgments.csv --k 3
```

The actual JSON field `cohort.metric_queries` is `2`, and
`challenger.metrics["3"]` includes:

```json
{
  "returned_items": 4,
  "judged_items": 1,
  "judged_fraction": 0.25
}
```

| Query | Returned at K=3 | Explicitly judged | Per-query judged fraction |
| --- | ---: | ---: | ---: |
| `q-short` | 1 | 1 | 1/1 |
| `q-long` | 3 | 0 | 0/3 |

Three denominators answer different questions:

- **Pooled returned positions (the audit):** 1 / (1 + 3) = **1/4**.
  What fraction of actual returned positions across metric queries has an
  explicit judgment? The three-hit query contributes three positions.
- **Requested K slots:** 1 / (2 × 3) = **1/6**. What fraction of the
  requested slots is filled by a judged result? This includes the two absent
  positions of the short query in the denominator.
- **Equal query weight:** (1/1 + 0/3) / 2 = **1/2**. What is the average
  within-query coverage when each of these nonempty queries gets equal weight?

Only the first is `judged_fraction` in this report. Explicit grade-0 judgments
would also count as judged; unjudged items are not known negatives. This is
an assessment-coverage diagnostic, not evidence of ranking quality.
