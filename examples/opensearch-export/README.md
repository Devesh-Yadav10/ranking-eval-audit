# Audit saved OpenSearch responses

Use one [Search API](https://docs.opensearch.org/latest/api-reference/search-apis/search/) response per query per run. This example needs only Python and local files. Keep raw queries and documents private.

From the repository root, create the synthetic inputs in a fresh working directory with the following command.

```sh
python3 - <<'PY'
import json
from pathlib import Path

root = Path("saved-search")
root.mkdir()
(root / "queries.csv").write_text(
    "query_id,decision_at\nq1,2026-12-01T00:00:00Z\nq2,2026-12-01T00:00:00Z\n",
    encoding="utf-8",
)
(root / "judgments.csv").write_text(
    "query_id,item_id,relevance\nq1,Z,1\nq1,A,0\nq2,Y,1\n", encoding="utf-8"
)
for arm, results in [
    ("baseline", {"q1": ["Z", "A"], "q2": []}),
    ("challenger", {"q1": ["A", "Z"], "q2": ["Y"]}),
]:
    (root / arm).mkdir()
    for qid, ids in results.items():
        hits = [{"_id": item, "_score": 1} for item in ids]
        response = {"timed_out": False, "_shards": {"failed": 0}, "hits": {"hits": hits}}
        (root / arm / f"{qid}.json").write_text(json.dumps(response), encoding="utf-8")
PY
python3 examples/opensearch-export/export.py saved-search/queries.csv saved-search/baseline saved-search/base.csv
python3 examples/opensearch-export/export.py saved-search/queries.csv saved-search/challenger saved-search/new.csv
python3 ranking_eval_audit.py saved-search/queries.csv saved-search/new.csv \
  --judgments saved-search/judgments.csv --baseline saved-search/base.csv \
  --k 1 2 --per-query-csv saved-search/pairs.csv
```

Both runs use the same stable query IDs, decision times and independent judgments.
A complete empty response produces no candidate rows, so q2 remains in the cohort
with zero baseline recall. Recollect timed-out, failed-shard or early-terminated
searches. The exporter checks all responses before creating a new CSV.

## Check the arithmetic

All hits tie at score 1. The exporter records their one-based positions as
`serving_rank`. In `pairs.csv`, Recall@1 changes by −1 for q1 and +1 for q2.
Both means are 0.5. Sorting ties by ID would put A before Z in both runs and
hide q1's loss.

Mean candidate recall rises from (1 + 0)/2 = 0.5 to (1 + 1)/2 = 1.
Each query has one relevant item. Mean nDCG@2 rises from (1 + 0)/2 = 0.5
to (1/log2(3) + 1)/2 ≈ 0.815465 as Z moves to second place and Y appears first.

## Use your own exports

Use short filename-safe query IDs and a consistent retrieval depth. Map each
index-scoped `_id` to the same stable item ID used by the judgments before
conversion. If IDs overlap across indices, use the index and ID together to
look up the canonical item. The example assumes this mapping is complete.

Use score-ordered hits with finite numeric `_score` values. Field-sorted exports
may have null scores or a different primary order. A score cannot reconstruct
that order. Do not invent scores for missing values.
