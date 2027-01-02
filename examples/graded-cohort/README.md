# Which queries enter graded ranking metrics?

These synthetic files contain three queries and one returned item per query.
The judgments, not retrieval success, decide which queries are scored.

| Query | Known judgments | Returned result | Included in metrics? |
| --- | --- | --- | --- |
| `q-missed` | `target` has grade 1, `other` has grade 0 | `other` | Yes, with zero Recall@1 |
| `q-zero` | `other` has grade 0 only | `other` | No, no known positive |
| `q-unknown` | None | `other` | No, no judgments |

Run from the repository root, using a fresh directory for the CSV export:

```sh
work=$(mktemp -d) || exit 1
python3 ranking_eval_audit.py examples/graded-cohort/queries.csv \
  examples/graded-cohort/candidates.csv \
  --judgments examples/graded-cohort/judgments.csv --k 1 \
  --per-query-csv "$work/per-query.csv" && cat "$work/per-query.csv"
```

The JSON report includes these cohort diagnostics:

```json
{
  "input_queries": 3,
  "metric_queries": 1,
  "queries_without_judgments": ["q-unknown"],
  "queries_with_zero_positive_judgments": ["q-zero"]
}
```

The challenger lists `q-missed` in `no_relevant_candidate_query_ids`.
Its `metrics["1"].recall` is 0.0 because the returned item is explicitly
irrelevant and the known positive was missed. The per-query export
contains exactly one data row:

```csv
query_id,k,challenger_recall,challenger_mrr,challenger_ndcg
q-missed,1,0.0,0.0,0.0
```

Here, one of three input queries enters the metric denominator. The
other two are excluded rather than scored as zero; having no known
positive does not prove that no relevant item exists. A retrieval miss,
by contrast, must remain a zero for a query with a known positive.

For an experiment comparison, reuse the same cohort and independently
collected judgments for both runs, even when one run returns no
candidates for a query. Check `input_queries`, `metric_queries`, both
exclusion lists, and which query IDs are included before comparing
means. Report coverage of the judged cohort alongside Recall@K; this
avoids mistaking a change in the evaluation denominator for a ranking
gain. The three synthetic queries illustrate membership, not real model
performance.
