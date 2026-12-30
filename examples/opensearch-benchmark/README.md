# Live OpenSearch benchmark on BEIR SciFact

Compare two lexical retrieval configurations on the same human-judged SciFact test queries. The script indexes the public corpus into a disposable OpenSearch index, queries the node, and passes both scored exports and the shared qrels to Ranking Evaluation Audit. The first run uses document abstracts. The second uses abstracts and titles, with title matches boosted 2× and the stronger field determining the score.

Both runs use the same single-shard index, standard analyzer, default BM25, and depth of 100. Results sort by descending score with document ID as the tie-breaker. The export records the returned hit position as serving rank. A successful response with zero hits leaves the query in the judged cohort. A partial or failed response stops the benchmark.

## Measured results

[The live run](https://github.com/eihabelradie/ranking-eval-audit/actions/runs/52787858186) indexed 5,183 documents and evaluated 300 test queries on OpenSearch 3.10.1. The [raw summary](summary.json) records the full precision.

| Configuration | Candidate recall at depth 100 | Recall@10 | nDCG@10 | Judged fraction@10 |
| --- | ---: | ---: | ---: | ---: |
| Abstract only | 0.8752 | 0.7709 | 0.6521 | 8.50% |
| Title and abstract | 0.8676 | 0.6777 | 0.5494 | 7.43% |

The title-aware run’s paired nDCG@10 delta was −0.1027 (approximate 95% interval −0.1348 to −0.0706), with 26 queries improving and 98 regressing. Both runs recovered a similar share of known positives within the first 100 hits, while the positions in the first 10 differed materially. The low judged fractions limit what can be inferred about unjudged results. This benchmark measures the two configurations on SciFact and supplies no evidence about the effect of title boosts on another corpus.

## Reproduce the run

Use Python 3.9+ and a **disposable local** node. The container below disables authentication and binds its HTTP port to loopback. Use a different host port if 9200 is already taken.

```sh
docker run --detach --name ranking-audit-search --publish 127.0.0.1:9200:9200 \
  --env discovery.type=single-node --env DISABLE_SECURITY_PLUGIN=true \
  --env DISABLE_INSTALL_DEMO_CONFIG=true --env 'OPENSEARCH_JAVA_OPTS=-Xms512m -Xmx512m' \
  opensearchproject/opensearch:3.10.1

curl --fail --silent --show-error \
  'http://127.0.0.1:9200/_cluster/health?wait_for_status=yellow&timeout=60s'

curl --fail --location \
  https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip \
  --output scifact.zip

PYTHONPATH=. python3 examples/opensearch-benchmark/run.py scifact.zip scifact-audit
docker rm --force ranking-audit-search
```

Run from the repository root. Use a new output directory each time. Pass `--url` to change the loopback port if necessary. The [manual GitHub workflow](../../.github/workflows/opensearch-benchmark.yml) runs the same benchmark. The script verifies the archive checksum and cleans up only the index it created. The download comes from [BEIR](https://github.com/beir-cellar/beir) and the underlying data comes from [SciFact](https://github.com/allenai/scifact).

The run writes `summary.json`, the full `report.json`, and `per-query.csv`. The per-query file includes each run’s Recall@10, MRR@10, nDCG@10, and paired deltas. It also writes the shared cohort, judgments, and each run’s ranked candidates so the comparison can be replayed without the node. The cohort uses a fixed placeholder timestamp because this benchmark has no feature-timing input.

## Try one comparison on your own system

Use a held-out set of queries with independent judgments. Save both score-sorted responses per query at the same depth. Map result IDs to the same item namespace, keep successful zero-hit queries, and re-run failed requests. [The OpenSearch export adapter](https://github.com/eihabelradie/ranking-eval-audit/issues/20#issuecomment-8216381493) maps saved responses to the audit CSVs. Use a new CSV output path:

```sh
ranking-eval-audit queries.csv challenger.csv --judgments judgments.csv \
  --baseline baseline.csv --k 10 --per-query-csv per-query.csv
```

Compare full-pool candidate recall before interpreting nDCG. Check judged coverage as well, because unjudged items can include relevant results. Use the per-query deltas to choose examples for inspection. This is one offline comparison on one domain with fixed query settings. The approximate interval describes variation across the test queries. No online outcomes are measured.

If you try it, share your export format, approximate cohort size, and any result that changed how you read the comparison. Keep raw queries and production data local. [Pilot discussion](https://github.com/eihabelradie/ranking-eval-audit/discussions/18)


## Inspect the published run without Docker

The [v0.4.0 per-query CSV](https://github.com/eihabelradie/ranking-eval-audit/releases/download/v0.4.0/scifact-per-query.csv) contains results from the live SciFact run. Use Python 3 to find the largest nDCG@10 drops without rerunning retrieval. The delta is challenger minus baseline, so negative values indicate regressions under the supplied relevance judgments.

```bash
curl --fail --silent --show-error --location \
  https://github.com/eihabelradie/ranking-eval-audit/releases/download/v0.4.0/scifact-per-query.csv \
  -o scifact-per-query.csv
python3 - <<'PY'
import csv
from statistics import mean

with open("scifact-per-query.csv", encoding="utf-8", newline="") as source:
    rows = list(csv.DictReader(source))

changes = [
    (float(row["delta_ndcg"]), row["query_id"])
    for row in rows if int(row["k"]) == 10
]
print(f"Queries: {len(changes)}")
print(f"Mean nDCG@10 change: {mean(delta for delta, _ in changes):+.4f}")
for delta, query_id in sorted(changes)[:5]:
    print(f"{query_id}: {delta:+.4f}")
PY
```

The published CSV produces 300 queries and a mean nDCG@10 change of `-0.1027`.
