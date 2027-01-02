# When the cutoff changes the preferred ranking

One synthetic query, judged once: `high-relevance` has grade 2,
`low-relevance` has grade 1, and `irrelevant-a` and `irrelevant-b` are
explicitly grade 0. The baseline serves the grade-1 item first and the two
irrelevant items next. The challenger serves an irrelevant item first, then
the grade-2 and grade-1 items.

Run from the repository root:

```sh
python3 ranking_eval_audit.py examples/cutoff/queries.csv \
  examples/cutoff/challenger.csv \
  --judgments examples/cutoff/judgments.csv \
  --baseline examples/cutoff/baseline.csv --k 1 3
```

| Run | nDCG@1 | nDCG@3 |
| --- | ---: | ---: |
| Baseline | 0.3333 | 0.2754 |
| Challenger | 0.0000 | 0.6590 |

At K=1 the baseline wins: its only shown item is relevant, while the
challenger's only shown item is not. At K=3 the challenger wins by a wide
margin, because both judged positives are inside the cutoff and the
grade-2 item outranks the grade-1 item. Neither ranking changed between
the two rows — only the cutoff did.

So choose K for the surface you are actually shipping before comparing
runs: K=1 answers "is the first result good?", K=3 answers "is the short
list good?", and they can prefer different systems. Report the cutoff
with every score. One synthetic query illustrates the mechanism only; it
is not evidence about any real system, and the paired interval is
unavailable with a single metric query.
