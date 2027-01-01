# When mismatched export depth inflates candidate recall

Both synthetic exports come from the same retrieval order for one query. Its
shared judgments give `a` and `b` grade 1 and `x` grade 0 (explicitly
irrelevant). The inputs need no packages, credentials, or search service.

- `queries.csv` and `judgments.csv` define the fixed evaluation cohort and qrels.
- `shallow.csv` saves only `a, x`; `deep.csv` also saves `b` at rank 3.
  The shared hits have identical scores and order.
- `deep-top2.csv` contains just the first two hits of `deep.csv`; it is
  therefore identical to `shallow.csv` in this example.

## Compare the exports as saved

Run from the repository root:

```sh
python3 ranking_eval_audit.py examples/mismatched-export-depth/queries.csv \
  examples/mismatched-export-depth/deep.csv \
  --baseline examples/mismatched-export-depth/shallow.csv \
  --judgments examples/mismatched-export-depth/judgments.csv --k 2
```

## Compare at a common depth

```sh
python3 ranking_eval_audit.py examples/mismatched-export-depth/queries.csv \
  examples/mismatched-export-depth/deep-top2.csv \
  --baseline examples/mismatched-export-depth/shallow.csv \
  --judgments examples/mismatched-export-depth/judgments.csv --k 2
```

Expected values in the JSON report (nDCG rounded to six decimals):

| Comparison | Run | `mean_candidate_recall` | `metrics["2"].recall` | `metrics["2"].ndcg` |
| --- | --- | ---: | ---: | ---: |
| As saved | Baseline | 0.5 | 0.5 | 0.613147 |
| As saved | Challenger | 1.0 | 0.5 | 0.613147 |
| Common depth | Baseline | 0.5 | 0.5 | 0.613147 |
| Common depth | Challenger | 0.5 | 0.5 | 0.613147 |

Full-pool candidate recall is the fraction of the two known positives in the
entire exported pool: one in the shallow file, two in the deep file. Recall@2
stays at 0.5. Both top-two lists have DCG 1, and the ideal DCG@2 is
`1 + 1/log2(3)`, so nDCG@2 is the same for both. The paired nDCG@2 mean
delta is zero in both comparisons. There is only one synthetic metric query,
so the paired confidence interval is unavailable.

The apparent full-pool recall gain here comes from export depth, not a
different retrieval order. Truncating the deeper export controls for the
observed depth difference; it cannot reveal what was beyond the shorter
export or prove that real systems retrieved the same items. When possible,
recollect both runs at the same requested depth and record the actual number
of hits returned and saved. Distinguish a genuinely short result list from
an export truncated after retrieval before claiming a retrieval gain.
