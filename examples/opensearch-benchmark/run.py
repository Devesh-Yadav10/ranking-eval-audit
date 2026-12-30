"""Compare two lexical OpenSearch queries on the BEIR SciFact test split."""

import argparse
import csv
import hashlib
import io
import json
import uuid
import zipfile
from itertools import islice
from pathlib import Path
from urllib.request import Request, urlopen

from ranking_eval_audit import audit_graded


ARCHIVE_SHA256 = "536e14446a0ba56ed1398ab1055f39fe852686ecad24a6306c80c490fa8e0165"
DEPTH = 100
CUTOFF = 10
BATCH_SIZE = 50
RUN_FIELDS = {"abstract": ["text"], "title_aware": ["title^2", "text"]}
OBSERVATION_TIME = "1970-01-01T00:00:00Z"


def request(url, path, method="GET", payload=None):
    content = None if payload is None else payload.encode("utf-8")
    kind = "application/x-ndjson" if path.startswith(("/_bulk", "/_msearch")) else "application/json"
    req = Request(url + path, data=content, headers={"Content-Type": kind}, method=method)
    with urlopen(req, timeout=90) as response:
        return json.load(response)


def ndjson(records):
    return "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records)


def batches(values, size):
    remaining = iter(values)
    while batch := list(islice(remaining, size)):
        yield batch


def json_lines(archive, name):
    with archive.open(f"scifact/{name}.jsonl") as source:
        for line in source:
            yield json.loads(line)


def write_csv(path, header, rows):
    with path.open("x", encoding="utf-8", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def load_queries(archive):
    with archive.open("scifact/qrels/test.tsv") as source:
        reader = csv.DictReader(io.TextIOWrapper(source, encoding="utf-8"), delimiter="\t")
        judgments = [(row["query-id"], row["corpus-id"], int(row["score"])) for row in reader]
    texts = {row["_id"]: row["text"] for row in json_lines(archive, "queries")}
    query_ids = dict.fromkeys(query_id for query_id, _, _ in judgments)
    return {query_id: texts[query_id] for query_id in query_ids}, judgments


def index_corpus(url, index, archive):
    indexed = 0
    for batch in batches(json_lines(archive, "corpus"), 500):
        records = []
        for document in batch:
            document_id = document["_id"]
            records.extend((
                {"index": {"_index": index, "_id": document_id}},
                {"doc_id": document_id, "title": document["title"], "text": document["text"]},
            ))
        result = request(url, "/_bulk", "POST", ndjson(records))
        if result["errors"]:
            first_error = next(item["index"]["error"] for item in result["items"] if "error" in item["index"])
            raise RuntimeError(f"OpenSearch bulk indexing failed: {first_error}")
        indexed += len(batch)
    request(url, f"/{index}/_refresh", "POST")
    return indexed


def search(url, index, queries, fields):
    for batch in batches(queries.items(), BATCH_SIZE):
        records = []
        for _, text in batch:
            records.extend((
                {"index": index},
                {
                    "size": DEPTH,
                    "_source": False,
                    "query": {"multi_match": {"query": text, "fields": fields, "type": "best_fields"}},
                    "sort": [{"_score": "desc"}, {"doc_id": "asc"}],
                },
            ))
        responses = request(url, "/_msearch?max_concurrent_searches=4", "POST", ndjson(records))["responses"]
        if len(responses) != len(batch):
            raise RuntimeError("OpenSearch returned the wrong number of search responses")
        for (query_id, _), response in zip(batch, responses):
            if "error" in response or response["timed_out"] or response["_shards"]["failed"]:
                raise RuntimeError(f"Failed or partial response for query {query_id}: {response}")
            for rank, hit in enumerate(response["hits"]["hits"], 1):
                yield query_id, hit["_id"], hit["_score"], rank


def summarize(report, version, document_count):
    runs = {}
    for label, key in (("abstract", "baseline"), ("title_aware", "challenger")):
        run = report[key]
        at_k = run["metrics"][str(CUTOFF)]
        runs[label] = {
            "mean_candidate_recall": run["mean_candidate_recall"],
            "recall_at_10": at_k["recall"],
            "ndcg_at_10": at_k["ndcg"],
            "judged_fraction_at_10": at_k["judged_fraction"],
            "queries_without_retrieved_positives": len(run["no_relevant_candidate_query_ids"]),
            "empty_candidate_queries": len(run["empty_candidate_query_ids"]),
        }
    return {
        "opensearch_version": version,
        "dataset": "BEIR SciFact test",
        "documents": document_count,
        "metric_queries": report["cohort"]["metric_queries"],
        "candidate_depth": DEPTH,
        "runs": runs,
        "paired_ndcg_at_10": report["paired_challenger_minus_baseline"][str(CUTOFF)]["ndcg"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="unaltered BEIR scifact.zip")
    parser.add_argument("output", type=Path, help="new directory for all run CSVs and reports")
    parser.add_argument("--url", default="http://127.0.0.1:9200", help="disposable OpenSearch node URL")
    args = parser.parse_args()
    if hashlib.sha256(args.archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        parser.error("archive does not match the pinned SciFact SHA-256")

    url = args.url.rstrip("/")
    version = request(url, "/")["version"]
    if version.get("distribution") != "opensearch":
        raise RuntimeError("The server did not identify itself as OpenSearch")
    args.output.mkdir()
    index = f"ranking-audit-scifact-{uuid.uuid4().hex}"
    settings = {
        "settings": {"number_of_shards": 1, "number_of_replicas": 0},
        "mappings": {"properties": {
            "doc_id": {"type": "keyword"},
            "text": {"type": "text", "analyzer": "standard"},
            "title": {"type": "text", "analyzer": "standard"},
        }},
    }
    request(url, f"/{index}", "PUT", json.dumps(settings))
    try:
        with zipfile.ZipFile(args.archive) as archive:
            queries, judgments = load_queries(archive)
            document_count = index_corpus(url, index, archive)
        write_csv(args.output / "queries.csv", ("query_id", "decision_at"),
                  ((query, OBSERVATION_TIME) for query in queries))
        write_csv(args.output / "judgments.csv", ("query_id", "item_id", "relevance"), judgments)
        for label, fields in RUN_FIELDS.items():
            write_csv(args.output / f"{label}.csv", ("query_id", "item_id", "score", "serving_rank"),
                      search(url, index, queries, fields))
        report = audit_graded(
            args.output / "queries.csv", args.output / "title_aware.csv",
            args.output / "judgments.csv", [CUTOFF], baseline_path=args.output / "abstract.csv",
            per_query_path=args.output / "per-query.csv",
        )
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        summary = json.dumps(summarize(report, version["number"], document_count), indent=2)
        (args.output / "summary.json").write_text(summary + "\n", encoding="utf-8")
        print(summary)
    finally:
        request(url, f"/{index}", "DELETE")


if __name__ == "__main__":
    main()
