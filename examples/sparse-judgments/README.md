# When sparse judgments change the apparent winner

Both runs return two results for two queries. On q1 the baseline ranks a known relevant item first, while the challenger ranks a new, unjudged item ahead of it. The q2 ranking is identical in both runs.

Run from the repository root:

```sh
python3 ranking_eval_audit.py examples/sparse-judgments/queries.csv \
  examples/sparse-judgments/challenger.csv \
  --baseline examples/sparse-judgments/baseline.csv \
  --judgments examples/sparse-judgments/judgments-initial.csv --k 1 2

python3 ranking_eval_audit.py examples/sparse-judgments/queries.csv \
  examples/sparse-judgments/challenger.csv \
  --baseline examples/sparse-judgments/baseline.csv \
  --judgments examples/sparse-judgments/judgments-expanded.csv --k 1 2
```

The expanded file adds one independently assessed judgment: q1's new item has grade 3, versus grade 1 for the old item. Nothing else changes.

| Judgments | Run | nDCG@1 | Judged fraction@1 | nDCG@2 | Judged fraction@2 |
| --- | --- | ---: | ---: | ---: | ---: |
| Initial | Baseline | 1.000 | 100% | 1.000 | 100% |
| Initial | Challenger | 0.500 | 50% | 0.815 | 75% |
| Expanded | Baseline | 0.571 | 100% | 0.566 | 100% |
| Expanded | Challenger | 1.000 | 100% | 1.000 | 100% |

Initially, the unjudged top result contributes zero gain but occupies rank 1. The challenger appears worse. After the added judgment, both runs use the same new ideal ranking; the baseline's nDCG drops because it misses the newly known positive. The comparison reverses even though neither system's scores or ranking changed.

The judged fraction warns that evaluation coverage differs; it does not prove that any unjudged item is relevant. A relevance team can prioritize judging pooled unjudged results near the cutoff, then evaluate both runs on the same independently collected judgments. These two synthetic queries demonstrate the mechanism, not statistical evidence of a better real system. Recall@1 is 0.75 for both expanded runs because q1 now has two known positives, while nDCG distinguishes which positive is first.
