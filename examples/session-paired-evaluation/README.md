# Resample sessions when several queries share one

The audit's interval treats queries as independent. Queries from the same session often rise and fall together, so that interval can look too narrow. This synthetic example keeps the per-query mean and resamples whole sessions instead. Use it when queries in a group can move together, as in a search session or visits by the same user. It needs only Python, and the CLI is unchanged.

Run it from the repository root:

```sh
python3 examples/session-paired-evaluation/check.py
```

```
+0.300 -0.1667 (-0.5, 0.5)
AAB 17 0.441176
```

## What the numbers mean

`pairs.csv` holds challenger-minus-baseline Recall@1 for ten queries. `sessions.csv` puts q1 to q8 in session A, q9 in B and q10 in C.

| Value | Question it answers |
| --- | --- |
| +0.300 | How much does the average **query** change? This is the audit's own mean. |
| -0.1667 | How much does the average **session** change? A, B and C count equally, so A's eight queries no longer dominate. |
| (-0.5, 0.5) | How uncertain is the per-query mean when whole sessions are resampled? |

The audit's interval for the same +0.300 is [+0.039, +0.561]. It excludes zero. The session interval does not.

Choose the average before looking at the results. The interval above belongs to the per-query mean. An interval for the per-session mean would be a different calculation.

## When a session is drawn twice

The draw A, A, B uses A's eight differences twice and B's once: 17 rows and a mean of 7.5/17 = 0.441176. Removing the repeated ID would leave nine rows and 3.5/9. `check.py` fails if that happens.

Each row is already a paired difference, so drawing a session draws both runs together.

## Limits of this fixture

Three sessions give only 27 equally likely ordered draws. The script lists all of them, so no seed is needed, and the nearest-rank 2.5th and 97.5th percentiles are the smallest and largest means. That shortcut is for this fixture. With real data, draw sessions at random many times with a fixed seed and take the percentiles.

Three sessions are enough to check the arithmetic, and too few to judge a ranking change.

## Regenerate the per-query export

Every query has two grade-1 judgments and each run returns one item at K=1. The challenger finds a relevant item for q1 to q8, and the baseline for q9 and q10. Run this from the repository root. It creates `session-audit`:

```sh
python3 - <<'PY'
from pathlib import Path

root = Path("session-audit")
root.mkdir()
ids = [f"q{i}" for i in range(1, 11)]
wins = {"challenger": ids[:8], "baseline": ids[8:]}
files = {
    "queries": ["query_id,decision_at"] + [f"{q},2026-12-01T00:00:00Z" for q in ids],
    "judgments": ["query_id,item_id,relevance"] + [f"{q},{item},1" for q in ids for item in ("a", "b")],
}
for run, found in wins.items():
    files[run] = ["query_id,item_id,score"] + [f"{q},{'a' if q in found else 'x'},1" for q in ids]
for name, lines in files.items():
    (root / f"{name}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
python3 ranking_eval_audit.py session-audit/queries.csv session-audit/challenger.csv \
  --judgments session-audit/judgments.csv --baseline session-audit/baseline.csv \
  --k 1 --per-query-csv session-audit/pairs.csv
python3 examples/session-paired-evaluation/check.py session-audit/pairs.csv
```

The last command prints the same two lines. The `pairs.csv` kept here has only the three columns the script reads.
