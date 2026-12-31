"""Break down judged fraction@K by provider group for two synthetic runs."""

from collections import defaultdict
import csv
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ranking_eval_audit import audit_graded, read_candidates, read_judgments, read_queries

HERE = Path(__file__).resolve().parent
K = 3
UNKNOWN_GROUP = "unknown"


def read_providers(path):
    mapping = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            item_id = row["item_id"].strip()
            group = row["provider_group"].strip()
            if item_id:
                mapping[item_id] = group or UNKNOWN_GROUP
    return mapping


def coverage_by_group(candidates, judgments, metric_queries, providers, k):
    stats = defaultdict(lambda: [0, 0])  # [judged_positions, returned_positions]
    for query_id in metric_queries:
        scored = candidates.get(query_id, {})
        top_k = sorted(scored, key=scored.__getitem__)[:k]
        qrels = judgments.get(query_id, {})
        for item_id in top_k:
            group = providers.get(item_id, UNKNOWN_GROUP)
            stats[group][1] += 1
            if item_id in qrels:  # grade 0 is explicit and counts as judged
                stats[group][0] += 1
    return dict(sorted(stats.items()))


def main():
    queries_path = HERE / "queries.csv"
    judgments_path = HERE / "judgments.csv"
    providers_path = HERE / "item_providers.csv"
    baseline_path = HERE / "baseline.csv"
    challenger_path = HERE / "challenger.csv"

    queries = read_queries(queries_path, single_target=False)
    judgments = read_judgments(judgments_path, queries)
    metric_queries = [
        query_id
        for query_id in queries
        if any(grade > 0 for grade in judgments.get(query_id, {}).values())
    ]
    providers = read_providers(providers_path)

    report = audit_graded(
        queries_path,
        challenger_path,
        judgments_path,
        [K],
        baseline_path=baseline_path,
    )

    print(f"Metric queries (positive judgment present): {metric_queries}")
    print(f"Excluded queries (no positive judgment): {[q for q in queries if q not in metric_queries]}")
    print()

    runs = [
        ("baseline", baseline_path, report["baseline"]["metrics"][str(K)]["judged_fraction"]),
        ("challenger", challenger_path, report["challenger"]["metrics"][str(K)]["judged_fraction"]),
    ]

    for name, path, pooled_from_report in runs:
        candidates = read_candidates(path, queries)
        grouped = coverage_by_group(candidates, judgments, metric_queries, providers, K)

        total_judged = sum(j for j, _ in grouped.values())
        total_returned = sum(r for _, r in grouped.values())
        pooled_from_groups = total_judged / total_returned

        assert abs(pooled_from_groups - pooled_from_report) < 1e-12, (
            f"{name}: group sum {pooled_from_groups} != report {pooled_from_report}"
        )

        print(f"Run: {name} (K={K})")
        print(f"{'provider_group':<14} {'judged':>6} {'returned':>8} {'ratio':>8}")
        for group, (judged, returned) in grouped.items():
            print(f"{group:<14} {judged:>6} {returned:>8} {judged / returned:>8.3f}")
        print(f"{'pooled':<14} {total_judged:>6} {total_returned:>8} {pooled_from_groups:>8.3f}")
        print(f"Matches graded report judged_fraction@{K}: {pooled_from_report:.3f}")
        print()


if __name__ == "__main__":
    main()
