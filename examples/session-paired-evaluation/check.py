"""Resample whole sessions for the ten-query fixture, keeping the runs paired."""

from csv import DictReader
from itertools import product
from pathlib import Path
from statistics import mean
import sys

HERE = Path(__file__).resolve().parent


def keyed(path, col):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in DictReader(f) if r.get("k", "1") == "1"]
    out = {r["query_id"]: r[col] for r in rows}
    assert len(out) == len(rows) == 10
    return out


s = keyed(HERE / "sessions.csv", "session_id")
d = keyed(sys.argv[1] if len(sys.argv) > 1 else HERE / "pairs.csv", "delta_recall")
assert s.keys() == d.keys() and set(s.values()) == set("ABC")


def pool(draw):
    return [float(d[q]) for sid in draw for q in s if s[q] == sid]


boot = sorted(mean(pool(draw)) for draw in product("ABC", repeat=3))
print(f"{mean(pool('ABC')):+.3f}", f"{mean(mean(pool(i)) for i in 'ABC'):+.4f}", (boot[0], boot[-1]))

# A session drawn twice must contribute all of its rows twice.
twice = pool("AAB")
assert len(twice) == 17 and abs(mean(twice) - 7.5 / 17) < 1e-12
print("AAB", len(twice), round(mean(twice), 6))
