"""Check retrieval and ranking in a graded audit JSON report on standard input."""

import argparse
import json
import math
import sys


def metric(report, path):
    value = report
    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            raise ValueError(f"missing metric {path}")
        value = value[key]
        if value is None:
            raise ValueError(f"null metric {path}")
    try:
        valid = type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(f"expected a finite number for {path}")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, required=True, help="nDCG cutoff in the report")
    parser.add_argument("--min-retrieval-delta", type=float, required=True,
                        help="minimum challenger-minus-baseline mean candidate recall change")
    parser.add_argument("--min-ndcg-delta", type=float, required=True,
                        help="minimum paired mean nDCG change (challenger minus baseline)")
    parser.add_argument("--tolerance", type=float, default=1e-9,
                        help="small explicit tolerance applied to both thresholds")
    args = parser.parse_args()
    if args.k <= 0:
        parser.error("--k must be positive")
    for option, value in (
        ("--min-retrieval-delta", args.min_retrieval_delta),
        ("--min-ndcg-delta", args.min_ndcg_delta),
        ("--tolerance", args.tolerance),
    ):
        if not math.isfinite(value):
            parser.error(f"{option} must be finite")
    if args.tolerance < 0:
        parser.error("--tolerance must not be negative")

    try:
        report = json.load(sys.stdin)
        challenger_recall = metric(report, "challenger.mean_candidate_recall")
        baseline_recall = metric(report, "baseline.mean_candidate_recall")
        recall_delta = challenger_recall - baseline_recall
        ndcg_delta = metric(
            report, f"paired_challenger_minus_baseline.{args.k}.ndcg.mean_delta"
        )
    except (OSError, ValueError) as error:
        parser.exit(2, f"error: {error}\n")

    checks = (
        ("Retrieval: challenger - baseline mean candidate recall",
         recall_delta, args.min_retrieval_delta),
        (f"Ranking: paired mean nDCG@{args.k} delta",
         ndcg_delta, args.min_ndcg_delta),
    )
    failed = False
    for name, value, minimum in checks:
        status = "FAIL" if value < minimum - args.tolerance else "PASS"
        print(f"{status} {name} = {value:.6g} (minimum {minimum:g}, tolerance {args.tolerance:g})")
        if status == "FAIL":
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
