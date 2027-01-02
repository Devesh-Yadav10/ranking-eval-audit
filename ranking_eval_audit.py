"""Audit retrieval, ranking, and feature timing against a fixed cohort."""

import argparse
import csv
import json
import math
from collections import defaultdict
from datetime import datetime
from heapq import nsmallest
from pathlib import Path
from statistics import fmean, mean, stdev


def rows(path, required, optional=()):
    """Read named CSV columns, with the input location attached to errors."""
    try:
        yield from _read_rows(path, required, optional)
    except UnicodeDecodeError as error:
        raise ValueError(f"{path}: expected UTF-8 CSV: {error}") from error
    except csv.Error as error:
        raise csv.Error(f"{path}: {error}") from error


def _read_rows(path, required, optional):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if reader.fieldnames is None or not set(required).issubset(reader.fieldnames):
            raise ValueError(f"{path}: expected columns {', '.join(required)}")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f"{path}: duplicate column names")
        names = list(required) + [name for name in optional if name in reader.fieldnames]
        for row in reader:
            location = f"{path}:{reader.line_num}"
            if None in row:
                raise ValueError(f"{location}: row has more fields than the header")
            if not all(row.get(name) and row[name].strip() for name in required):
                raise ValueError(f"{location}: required fields must be populated")
            yield location, {name: (row[name] or "").strip() for name in names}


def timestamp(value, location):
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{location}: invalid ISO 8601 timestamp {value!r}") from error
    if parsed.utcoffset() is None:
        raise ValueError(f"{location}: timestamps must include a UTC offset")
    return parsed


def metrics(ranks, cutoffs):
    if not ranks:
        return None
    report = {}
    for cutoff in cutoffs:
        hits = [rank for rank in ranks if rank is not None and rank <= cutoff]
        recall = len(hits) / len(ranks)
        report[str(cutoff)] = {
            "recall": recall,
            "mrr": sum(1 / rank for rank in hits) / len(ranks),
            "ndcg": sum(1 / math.log2(rank + 1) for rank in hits) / len(ranks),
        }
    return report


def validate_cutoffs(cutoffs):
    if not cutoffs or any(type(k) is not int or k <= 0 for k in cutoffs):
        raise ValueError("cutoffs must be positive integers")
    return sorted(set(cutoffs))


def read_queries(path, single_target):
    columns = ("query_id", "decision_at", "relevant_item_id") if single_target else (
        "query_id", "decision_at",
    )
    queries = {}
    for location, row in rows(path, columns):
        query = row["query_id"]
        if query in queries:
            raise ValueError(f"{location}: duplicate query {query!r}")
        queries[query] = (timestamp(row["decision_at"], location), row.get("relevant_item_id"))
    if not queries:
        raise ValueError(f"{path}: the evaluation cohort is empty")
    return queries


def read_candidates(candidate_path, queries):
    """Return each candidate's ascending sort key, with score as the primary key."""
    candidates = defaultdict(dict)
    used_positions = defaultdict(set)
    columns = ("query_id", "item_id", "score")
    for location, row in rows(candidate_path, columns, optional=("serving_rank",)):
        query, item, raw_score = (row[name] for name in columns)
        if query not in queries:
            raise ValueError(f"{location}: candidate references unknown query {query!r}")
        if item in candidates[query]:
            raise ValueError(f"{location}: duplicate candidate {item!r} for query {query!r}")
        try:
            score = float(raw_score)
        except ValueError as error:
            raise ValueError(f"{location}: invalid score {raw_score!r}") from error
        if not math.isfinite(score):
            raise ValueError(f"{location}: score must be finite")
        tie_break = item
        if "serving_rank" in row:
            raw_rank = row["serving_rank"]
            if not raw_rank:
                raise ValueError(f"{location}: serving_rank is missing")
            try:
                serving_rank = int(raw_rank) if raw_rank.isascii() and raw_rank.isdigit() else 0
            except ValueError as error:
                raise ValueError(f"{location}: serving_rank must be a positive integer, not {raw_rank!r}") from error
            if serving_rank <= 0:
                raise ValueError(f"{location}: serving_rank must be a positive integer, not {raw_rank!r}")
            if serving_rank in used_positions[query]:
                raise ValueError(f"{location}: duplicate serving_rank {serving_rank} for query {query!r}")
            used_positions[query].add(serving_rank)
            tie_break = serving_rank
        candidates[query][item] = (-score, tie_break)

    return candidates


def audit(query_path, candidate_path, cutoffs, feature_path=None):
    """Return the single-target report, including version 0.1 field names."""
    cutoffs = validate_cutoffs(cutoffs)
    queries = read_queries(query_path, single_target=True)
    candidates = read_candidates(candidate_path, queries)
    ranks = []
    missing_targets = []
    empty_queries = []
    candidate_counts = []
    for query, (_, target) in queries.items():
        rank_keys = candidates.get(query, {})
        candidate_counts.append(len(rank_keys))
        if not rank_keys:
            empty_queries.append(query)
        if target not in rank_keys:
            missing_targets.append(query)
            ranks.append(None)
            continue
        # Count what beats the target without sorting the candidate set.
        target_key = rank_keys[target]
        rank = 1 + sum(key < target_key for key in rank_keys.values())
        ranks.append(rank)

    retrievable_ranks = [rank for rank in ranks if rank is not None]
    result = {
        "queries": len(queries),
        "queries_with_target_in_candidates": len(retrievable_ranks),
        "candidate_coverage": len(retrievable_ranks) / len(queries),
        "mean_candidates_per_query": mean(candidate_counts),
        "missing_target_query_ids": missing_targets,
        "empty_candidate_query_ids": empty_queries,
        "all_queries": metrics(ranks, cutoffs),
        "retrievable_queries_only": metrics(retrievable_ranks, cutoffs),
    }
    if feature_path is not None:
        result["feature_timing"] = feature_timing(feature_path, queries)
    return result


def read_judgments(path, queries):
    judgments = defaultdict(dict)
    for location, row in rows(path, ("query_id", "item_id", "relevance")):
        query, item, raw_grade = (row[name] for name in ("query_id", "item_id", "relevance"))
        if query not in queries:
            raise ValueError(f"{location}: judgment references unknown query {query!r}")
        if item in judgments[query]:
            raise ValueError(f"{location}: duplicate judgment {item!r} for query {query!r}")
        try:
            grade = int(raw_grade)
        except ValueError as error:
            raise ValueError(f"{location}: relevance must be an integer from 0 to 30") from error
        if not 0 <= grade <= 30:
            raise ValueError(f"{location}: relevance must be an integer from 0 to 30")
        judgments[query][item] = grade
    return judgments


def query_metrics(ranked, positives, cutoffs, discounts):
    ideal = sorted(positives.values(), reverse=True)[:cutoffs[-1]]
    scores = []
    hits = 0
    reciprocal_rank = dcg = ideal_dcg = 0.0
    for index in range(max(len(ranked), len(ideal))):
        discount = discounts[index]
        rank = index + 1
        grade = positives.get(ranked[index], 0) if index < len(ranked) else 0
        if grade:
            hits += 1
            if hits == 1:
                reciprocal_rank = 1 / rank
            dcg += ((1 << grade) - 1) * discount
        if index < len(ideal):
            ideal_dcg += ((1 << ideal[index]) - 1) * discount
        scores.append((hits / len(positives), reciprocal_rank, dcg / ideal_dcg))
    return [scores[min(cutoff, len(scores)) - 1] for cutoff in cutoffs]


METRIC_NAMES = ("recall", "mrr", "ndcg")


def graded_run(candidates, judgments, positives, cutoffs):
    """Collect per-query scores and assessment coverage for one model run."""
    max_k = cutoffs[-1]
    # Cap work at the largest list that can affect the report.
    max_depth = max(max(map(len, candidates.values()), default=0),
                    max(map(len, positives.values()), default=0), 1)
    depth = min(max_k, max_depth)
    effective_cutoffs = [min(cutoff, depth) for cutoff in cutoffs]
    discounts = [1 / math.log2(rank + 1) for rank in range(1, depth + 1)]
    per_query = {}
    retrieved_fractions = []
    target_missing = []
    empty_queries = []
    returned_counts = [0] * len(cutoffs)
    judged_counts = [0] * len(cutoffs)
    for query, relevant in positives.items():
        rank_keys = candidates.get(query, {})
        if not rank_keys:
            empty_queries.append(query)
        retrieved = sum(item in rank_keys for item in relevant)
        retrieved_fractions.append(retrieved / len(relevant))
        if not retrieved:
            target_missing.append(query)
        ranked = nsmallest(max_k, rank_keys, key=rank_keys.__getitem__)
        per_query[query] = query_metrics(ranked, relevant, effective_cutoffs, discounts)
        judged = 0
        next_rank = 0
        for index, cutoff in enumerate(effective_cutoffs):
            end = min(cutoff, len(ranked))
            judged += sum(ranked[position] in judgments[query] for position in range(next_rank, end))
            next_rank = end
            judged_counts[index] += judged
            returned_counts[index] += end

    summaries = {}
    for index, cutoff in enumerate(cutoffs):
        returned = returned_counts[index]
        summaries[str(cutoff)] = {
            **{
                metric: fmean(values[index][position] for values in per_query.values())
                if per_query else None
                for position, metric in enumerate(METRIC_NAMES)
            },
            "returned_items": returned,
            "judged_items": judged_counts[index],
            "judged_fraction": judged_counts[index] / returned if returned else None,
        }
    report = {
        "queries_with_any_relevant_candidate": len(positives) - len(target_missing),
        "candidate_hit_rate": (len(positives) - len(target_missing)) / len(positives)
        if positives else None,
        "mean_candidate_recall": fmean(retrieved_fractions) if retrieved_fractions else None,
        "no_relevant_candidate_query_ids": target_missing,
        "empty_candidate_query_ids": empty_queries,
        "metrics": summaries,
    }
    return report, per_query


def paired_delta(challenger, baseline, cutoffs):
    """Compare query-paired means with approximate 95% normal intervals."""
    comparison = {}
    for index, cutoff in enumerate(cutoffs):
        comparison[str(cutoff)] = {}
        for position, metric in enumerate(METRIC_NAMES):
            differences = [
                scores[index][position] - baseline[query][index][position]
                for query, scores in challenger.items()
            ]
            average = fmean(differences) if differences else None
            interval = None
            if len(differences) > 1:
                margin = 1.96 * stdev(differences) / math.sqrt(len(differences))
                interval = [average - margin, average + margin]
            comparison[str(cutoff)][metric] = {
                "mean_delta": average,
                "ci95_normal": interval,
                "improved_queries": sum(value > 0 for value in differences),
                "regressed_queries": sum(value < 0 for value in differences),
            }
    return comparison


def write_per_query(path, challenger, baseline, cutoffs):
    """Write one row per metric query and cutoff, with paired columns when a baseline is given."""
    prefixes = ("challenger",) if baseline is None else ("challenger", "baseline", "delta")
    with path.open("x", encoding="utf-8", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        writer.writerow(["query_id", "k", *(f"{prefix}_{metric}" for prefix in prefixes for metric in METRIC_NAMES)])
        for query, scores in challenger.items():
            for index, cutoff in enumerate(cutoffs):
                values = list(scores[index])
                if baseline is not None:
                    reference = baseline[query][index]
                    values += reference
                    values += [new - old for new, old in zip(scores[index], reference)]
                writer.writerow([query, cutoff, *values])


def audit_graded(query_path, candidate_path, judgment_path, cutoffs,
                 *, baseline_path=None, feature_path=None, per_query_path=None):
    """Audit ranked outputs with separate, potentially incomplete graded judgments."""
    cutoffs = validate_cutoffs(cutoffs)
    queries = read_queries(query_path, single_target=False)
    judgments = read_judgments(judgment_path, queries)
    positives = {}
    no_judgments = []
    no_positive = []
    for query in queries:
        if query not in judgments:
            no_judgments.append(query)
            continue
        relevant = {item: grade for item, grade in judgments[query].items() if grade > 0}
        if relevant:
            positives[query] = relevant
        else:
            no_positive.append(query)
    challenger, scores = graded_run(
        read_candidates(candidate_path, queries), judgments, positives, cutoffs,
    )
    report = {
        "cohort": {
            "input_queries": len(queries),
            "metric_queries": len(positives),
            "queries_without_judgments": no_judgments,
            "queries_with_zero_positive_judgments": no_positive,
        },
        "challenger": challenger,
    }
    baseline_scores = None
    if baseline_path is not None:
        report["baseline"], baseline_scores = graded_run(
            read_candidates(baseline_path, queries), judgments, positives, cutoffs,
        )
        report["paired_challenger_minus_baseline"] = paired_delta(scores, baseline_scores, cutoffs)
    if feature_path is not None:
        report["feature_timing"] = feature_timing(feature_path, queries)
    if per_query_path is not None:
        write_per_query(per_query_path, scores, baseline_scores, cutoffs)
    return report


def feature_timing(path, queries):
    columns = ("query_id", "feature", "event_at", "available_at")
    findings = []
    observed_queries = set()
    count = 0
    for location, row in rows(path, columns):
        query, feature, event_value, available_value = (row[name] for name in columns)
        if query not in queries:
            raise ValueError(f"{location}: feature references unknown query {query!r}")
        decision, _ = queries[query]
        event = timestamp(event_value, location)
        available = timestamp(available_value, location)
        observed_queries.add(query)
        count += 1
        violations = []
        if event > decision:
            violations.append("event_after_decision")
        if available > decision:
            violations.append("available_after_decision")
        if violations:
            findings.append({"query_id": query, "feature": feature, "violations": violations})
    return {
        "rows_checked": count,
        "queries_with_feature_rows": len(observed_queries),
        "findings": findings,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queries", type=Path, help="fixed evaluation cohort CSV")
    parser.add_argument("candidates", type=Path, help="scored candidates CSV")
    parser.add_argument("--features", type=Path, help="optional feature timestamp CSV")
    parser.add_argument("--judgments", type=Path, help="separate graded relevance judgments CSV")
    parser.add_argument("--baseline", type=Path, help="baseline candidates CSV (requires --judgments)")
    parser.add_argument("--per-query-csv", type=Path,
                        help="write per-query graded metrics to a new CSV (requires --judgments)")
    parser.add_argument("--k", type=int, nargs="+", default=[1, 5, 10])
    args = parser.parse_args()
    try:
        if args.baseline is not None and args.judgments is None:
            parser.error("--baseline requires --judgments")
        if args.per_query_csv is not None and args.judgments is None:
            parser.error("--per-query-csv requires --judgments")
        if args.judgments is None:
            report = audit(args.queries, args.candidates, args.k, args.features)
        else:
            report = audit_graded(
                args.queries, args.candidates, args.judgments, args.k,
                baseline_path=args.baseline, feature_path=args.features,
                per_query_path=args.per_query_csv,
            )
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f"error: {error}\n")


if __name__ == "__main__":
    main()
