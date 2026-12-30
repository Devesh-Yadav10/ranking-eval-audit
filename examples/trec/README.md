# A tiny TREC-style graded audit

The synthetic files represent one search query and three judged documents in
TREC-style whitespace-separated formats. No data download is needed.

- `qrels.txt`: query ID, iteration (unused), document ID, relevance grade.
- `run.txt`: query ID, Q0 (unused), document ID, rank, score, run tag (unused).
- `queries.csv`: fixed labeled query cohort, with an illustrative decision time.

From the repository root, regenerate the two included CSVs and run the audit:

```sh
python3 examples/trec/convert.py
python3 ranking_eval_audit.py examples/trec/queries.csv examples/trec/candidates.csv \
  --judgments examples/trec/judgments.csv --k 1 2 3
```

The converter copies the qrels query/document/grade fields into
`query_id,item_id,relevance`, and run query/document/score/rank fields into
`query_id,item_id,score,serving_rank`. It is a minimal example for the bundled
fixtures, not a general TREC parser. The CLI sorts by descending score, using
serving rank only for ties; the example scores and ranks agree. For a real
export, preserve the full held-out query cohort, map document IDs into the
same namespace and check score/rank consistency.

| Rank | Document | Relevance |
| --- | --- | --- |
| 1 | doc-new | Unjudged (no qrels row) |
| 2 | doc-a | 3 |
| 3 | doc-c | 0 (explicit negative) |
| Not retrieved | doc-b | 1 |

All metrics are for the one query (`q1`). Values rounded to six decimals:

| K | Recall@K | nDCG@K | Judged fraction@K |
| --- | --- | --- | --- |
| 1 | 0.000000 | 0.000000 | 0.000000 |
| 2 | 0.500000 | 0.578764 | 0.500000 |
| 3 | 0.500000 | 0.578764 | 0.666667 |

There are two known positives, but only doc-a is retrieved. At K=2, Recall is
1/2. The discounted gain is 7/log2(3), because the grade-3 result sits at
rank 2. Ideal discounted gain is 7 + 1/log2(3), including the grade-1
document absent from the run. Their ratio is about 0.578764.

Unjudged doc-new has zero observed gain but is not a confirmed negative;
doc-c is a confirmed negative. Both keep their rank positions. Candidate
hit rate is 1, but mean candidate recall remains 0.5. That distinction and
the judged fraction help separate retrieval misses from incomplete labeling.
