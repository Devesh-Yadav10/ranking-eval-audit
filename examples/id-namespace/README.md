# When item IDs use different namespaces

The judgment for synthetic query `q1` assigns grade 1 to item `42`. Both
exports return that same item at rank 1 with score 0.8, but the unaligned
export identifies it as `catalog:42`. The audit joins on exact item IDs;
it cannot infer that these strings refer to the same document.

Run from the repository root:

```sh
python3 ranking_eval_audit.py examples/id-namespace/queries.csv \
  examples/id-namespace/aligned.csv \
  --baseline examples/id-namespace/unaligned.csv \
  --judgments examples/id-namespace/judgments.csv --k 1
```

The JSON report contains these results (all values are fractions):

| Report field | Unaligned (baseline) | Aligned (challenger) |
| --- | ---: | ---: |
| `mean_candidate_recall` | 0.0 | 1.0 |
| `metrics["1"].recall` | 0.0 | 1.0 |
| `metrics["1"].judged_fraction` | 0.0 | 1.0 |

Both runs return one item. The unaligned run has zero judged items, and
lists `q1` among queries with no relevant candidate. The aligned run has
one judged item. The score and serving rank did not change: the apparent
retrieval and ranking improvement is an ID-join correction, not evidence
of a better model.

For a real export, use a versioned lookup from source namespace and item
ID to canonical ID, pinned to the evaluated catalog snapshot. Check for
ambiguous mappings and unintended many-to-one collisions across sources
before applying it, and verify that any deliberate aliases really refer
to the same document. Keep unmatched IDs visible and report their counts;
do not silently drop candidates or labeled queries. A low join rate needs
investigation before comparing ranking metrics. Never normalize IDs simply
to make the metrics improve.
