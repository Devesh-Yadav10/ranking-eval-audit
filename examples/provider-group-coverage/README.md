# Judged coverage by provider group

The graded report computes a single pooled `judged_fraction@K` across all returned positions in the metric-query cohort. This example splits that number by provider group using two synthetic runs, shared queries and judgments, and a separate item-to-provider mapping.

Run from the repository root (no extra packages needed):

```sh
python3 examples/provider-group-coverage/analyze.py
```

## How the grouping works

- **Metric-query cohort**: Uses the same cohort as `ranking_eval_audit.py` — queries with at least one positive judgment. Query `q3` only has a grade-0 judgment (`e5`), so it is excluded.
- **Fixed top K before grouping**: Each run is truncated to its served top `K=3` per query before assigning provider groups.
- **Grade 0 counts as judged**: Explicit negative judgments (`q1,e2,0` and `q1,m3,0`) stay in the numerator.
- **Missing metadata**: Item `u1` is absent from `item_providers.csv` and is placed in the `unknown` bucket instead of being dropped.

## Results at K=3

Both runs return 6 positions across the two metric queries (`q1`, `q2`) and have the same pooled `judged_fraction@3` of `0.667` (`4 / 6`). Inside the groups, coverage shifts in opposite directions:

| Provider group | Baseline (judged / returned) | Baseline ratio | Challenger (judged / returned) | Challenger ratio |
| --- | ---: | ---: | ---: | ---: |
| `established` | 3 / 3 | 1.000 | 2 / 3 | 0.667 |
| `emerging` | 1 / 2 | 0.500 | 2 / 2 | 1.000 |
| `unknown` | 0 / 1 | 0.000 | 0 / 1 | 0.000 |
| **Pooled** | **4 / 6** | **0.667** | **4 / 6** | **0.667** |

Summing the group numerators and denominators recovers `4 / 6 = 0.667` for both runs, which `analyze.py` asserts matches `ranking_eval_audit.audit_graded(...)` directly.

## Coverage vs. exposure

Judgment coverage (`judged / returned`) measures how much of a group's returned slots have an explicit label. It does **not** measure exposure (impression share, click share, or rank-weighted visibility). A group with 100% coverage may still appear rarely, and a group with 0% coverage may still receive heavy traffic.

What this breakdown can tell you is **where label gaps sit**: here, `established` loses coverage in the challenger (`q2` introduces unjudged `e4`), while `u1` in `unknown` has both a missing judgment and missing provider metadata. To compare the runs fairly, fix the provider mapping gap and collect independent judgments for the unjudged items (`e4`, `m2`, `u1`) before interpreting offline metric deltas.
