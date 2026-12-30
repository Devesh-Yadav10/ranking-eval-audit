"""Convert the bundled synthetic TREC qrels/run fixtures to audit CSV files."""

import csv
from pathlib import Path


def convert(directory: Path) -> None:
    with (directory / "qrels.txt").open(encoding="utf-8") as source, (
        directory / "judgments.csv"
    ).open("w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        writer.writerow(["query_id", "item_id", "relevance"])
        for line in source:
            query_id, _, document_id, grade = line.split()
            writer.writerow([query_id, document_id, grade])

    with (directory / "run.txt").open(encoding="utf-8") as source, (
        directory / "candidates.csv"
    ).open("w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        writer.writerow(["query_id", "item_id", "score", "serving_rank"])
        for line in source:
            query_id, _, document_id, rank, score, _ = line.split()
            writer.writerow([query_id, document_id, score, rank])


if __name__ == "__main__":
    convert(Path(__file__).resolve().parent)
