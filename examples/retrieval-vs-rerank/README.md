# Separate retrieval gains from reranking gains

This local synthetic example keeps judgments and the query cohort fixed across three runs. All inputs are made up; no packages, credentials, or services are needed.

Two metric queries with graded judgments:

| Query | Positive judgments |
| --- | --- |
| `q1` | `a` = 3, `b` = 1 |
| `q2` | `c` = 2, `d` = 1 |

Three runs over the same two queries:

- `baseline.csv` retrieves `b, x` for `q1` and `d, c, y` for `q2`. It misses `a` on `q1` entirely.
- `reranker.csv` uses the **identical candidate pool** as baseline (`b, x` on `q1`; `d, c, y` on `q2`); it only reorders `q2` to put `c` ahead of `d` while keeping `q1` unchanged.
- `better-retrieval.csv` restores the missing positive `a` on `q1` (pool becomes `a, b, x`) while leaving `q2` at the baseline order.

## Reranking only: nDCG changes, candidate recall stays fixed

```sh
python3 ranking_eval_audit.py examples/retrieval-vs-rerank/queries.csv \
  examples/retrieval-vs-rerank/reranker.csv \
  --judgments examples/retrieval-vs-rerank/judgments.csv \
  --baseline examples/retrieval-vs-rerank/baseline.csv --k 2
```

Key values:

- `baseline.mean_candidate_recall` = **0.75** and `challenger.mean_candidate_recall` = **0.75** (paired delta **0**): the candidate pool did not change, so full-pool recall cannot move.
- `baseline.metrics["2"].ndcg` = `0.463876605689036`, `challenger.metrics["2"].ndcg` = `0.5655228151937827`.
- `paired_challenger_minus_baseline["2"].ndcg.mean_delta` = **0.10164620950474668**.

Hand check for `q2` at cutoff 2: ideal DCG is `3 + 1/log2(3) = 3.63093` (grades 2 and 1 give gains 3 and 1). Baseline order `d, c` has DCG `1 + 3/log2(3) = 2.89279`, so nDCG = `2.89279 / 3.63093 = 0.79677`. Reranker order `c, d` has DCG `3 + 1/log2(3) = 3.63093`, so nDCG = **1.0**. `q1` is unchanged at `1 + 1/log2(3)` over `3 + 1/log2(3)` = `0.13105` in both runs. Mean baseline nDCG@2 = `(0.13105 + 0.79677) / 2 = 0.46388`; mean challenger nDCG@2 = `(0.13105 + 1.0) / 2 = 0.56552`; delta = `0.10165`.

## Better retrieval: restoring a missing positive changes candidate recall

```sh
python3 ranking_eval_audit.py examples/retrieval-vs-rerank/queries.csv \
  examples/retrieval-vs-rerank/better-retrieval.csv \
  --judgments examples/retrieval-vs-rerank/judgments.csv \
  --baseline examples/retrieval-vs-rerank/baseline.csv --k 2
```

Key values:

- `baseline.mean_candidate_recall` = **0.75** → `challenger.mean_candidate_recall` = **1.0** (paired delta **0.25**): restoring `a` on `q1` changed the pool, not the ordering of `q2`.
- `paired_challenger_minus_baseline["2"].ndcg.mean_delta` = **0.43447718480621733**.

Hand check for `q1`: baseline pool `{b}` has 1 of 2 positives (candidate recall 0.5); new pool `{a, b}` has both (candidate recall 1.0). Averaged with unchanged `q2` (both positives present, recall 1.0), mean candidate recall rises from `(0.5 + 1.0) / 2 = 0.75` to `1.0`. At cutoff 2, `q1` nDCG goes from `0.13105` to `(3 + 1/log2(3)) / (3 + 1/log2(3)) = 1.0`; `q2` stays at baseline `0.79677`. Mean baseline nDCG@2 = `0.46388`, challenger = `(1.0 + 0.79677) / 2 = 0.89835`, delta = `0.43448`.

## Reading the difference

- **Reranker on an identical pool**: `mean_candidate_recall` delta is 0 while nDCG@2 rises — a ranking gain.
- **Better retrieval**: `mean_candidate_recall` rises when a missing positive is restored; nDCG@2 rises too, partly because the new candidate is now available to rank.

With only two metric queries the approximate 95% intervals are wide and cross zero for the retrieval change; the hand-calculated deltas show the mechanism, not a production release decision.
