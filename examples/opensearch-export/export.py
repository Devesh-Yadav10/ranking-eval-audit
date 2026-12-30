import csv
import json
import math
import sys
from pathlib import Path

queries, responses, output = map(Path, sys.argv[1:])
with queries.open(encoding="utf-8-sig", newline="") as source:
    query_ids = [row["query_id"] for row in csv.DictReader(source)]

rows = []
for query_id in query_ids:
    if not query_id or "/" in query_id or "\\" in query_id or ":" in query_id:
        raise ValueError("Expected a filename-safe query ID")
    path = responses / f"{query_id}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if (
        payload["timed_out"] is not False
        or payload.get("terminated_early", False) is not False
        or payload["_shards"]["failed"] != 0
    ):
        raise ValueError(f"Incomplete search response: {path}")
    for position, hit in enumerate(payload["hits"]["hits"], 1):
        score = hit["_score"]
        if type(score) not in (int, float) or not math.isfinite(score):
            raise ValueError(f"Expected a finite _score: {path}")
        rows.append((query_id, hit["_id"], score, position))

with output.open("x", encoding="utf-8", newline="") as target:
    writer = csv.writer(target)
    writer.writerow(["query_id", "item_id", "score", "serving_rank"])
    writer.writerows(rows)
