"""Convert flat, complete saved Vespa JSON results to ranking audit CSV."""

import argparse
import csv
import json
import math
import re
from pathlib import Path


def query_ids(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if not reader.fieldnames or reader.fieldnames.count("query_id") != 1:
            raise ValueError(f"{path}: expected one query_id column")
        ids, seen = [], set()
        for row in reader:
            qid = row.get("query_id")
            if not qid or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", qid):
                raise ValueError(f"{path}:{reader.line_num}: expected a filename-safe query ID")
            if None in row or qid in seen:
                raise ValueError(f"{path}:{reader.line_num}: duplicate query or malformed row")
            ids.append(qid)
            seen.add(qid)
    if not ids:
        raise ValueError(f"{path}: empty query cohort")
    return ids


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key!r}")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError(f"non-JSON number {value!r}")


def read_hits(path):
    try:
        payload = json.loads(path.read_text(encoding="utf-8"),
                             object_pairs_hook=unique_object, parse_constant=invalid_constant)
    except (ValueError, UnicodeError) as error:
        raise ValueError(f"{path}: invalid JSON: {error}") from error
    root = payload.get("root") if isinstance(payload, dict) else None
    if not isinstance(root, dict):
        raise ValueError(f"{path}: expected a Vespa root object")
    coverage = root.get("coverage")
    if ("error" in payload or "error" in root or root.get("errors", []) != []
            or not isinstance(coverage, dict)
            or coverage.get("coverage") != 100 or coverage.get("full") is not True):
        raise ValueError(f"{path}: incomplete search response (errors or unconfirmed full coverage)")
    degraded = coverage.get("degraded", {})
    results, full = coverage.get("results"), coverage.get("resultsFull")
    if (not isinstance(degraded, dict) or any(flag is not False for flag in degraded.values())
            or type(results) is not int or type(full) is not int or results < 1 or results != full):
        raise ValueError(f"{path}: incomplete search response (degraded or partial results)")
    fields = root.get("fields", {})
    if not isinstance(fields, dict):
        raise ValueError(f"{path}: expected root.fields object")
    # Default Vespa rendering may omit children when no hits were returned.
    children = root.get("children", [] if type(fields.get("totalCount")) is int
                        and fields["totalCount"] == 0 else None)
    if not isinstance(children, list):
        raise ValueError(f"{path}: expected flat root.children or a confirmed zero-hit result")
    zero_hits = type(fields.get("totalCount")) is int and fields["totalCount"] == 0
    if not children and not zero_hits:
        raise ValueError(f"{path}: empty children without a confirmed zero-hit result")
    if children and zero_hits:
        raise ValueError(f"{path}: nonempty children contradict zero totalCount")
    seen, hits, previous = set(), [], math.inf
    for position, hit in enumerate(children, 1):
        if (not isinstance(hit, dict) or "children" in hit or hit.get("label")
                or hit.get("errors", []) != []):
            raise ValueError(f"{path}: expected a flat document hit at position {position}")
        item, score = hit.get("id"), hit.get("relevance")
        if not isinstance(item, str) or not item or item != item.strip() or item in seen:
            raise ValueError(f"{path}: missing, ambiguous or duplicate item ID at position {position}")
        try:
            valid = type(score) in (int, float) and math.isfinite(score)
        except OverflowError:
            valid = False
        if not valid or float(score) > previous:
            raise ValueError(f"{path}: expected finite descending relevance at position {position}")
        seen.add(item)
        previous = float(score)
        hits.append((item, score, position))
    return hits


def convert(queries, responses, output):
    rows = []
    for qid in query_ids(queries):
        rows.extend((qid, *hit) for hit in read_hits(responses / f"{qid}.json"))
    # Validate all cohort responses before opening a new output. Do not overwrite
    # an input file or silently replace the result of an earlier audit.
    with output.open("x", encoding="utf-8", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        writer.writerow(["query_id", "item_id", "score", "serving_rank"])
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queries", type=Path)
    parser.add_argument("responses", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        convert(args.queries, args.responses, args.output)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
