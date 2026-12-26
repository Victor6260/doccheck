"""Run one extraction method on a split and score it.

Run from the project root:  python -m scripts.evaluate baseline

Saves every single judgement to results/<method>_<split>.csv for error analysis.
"""
import argparse
import csv
import importlib
import json
import time
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from doccheck.schema import load_schema
from doccheck.scoring import judge

DATA = Path("data")
RESULTS = Path("results")
KINDS = ["correct", "wrong", "missed", "fabricated"]


def to_types(model, raw):
    """Turn "2026-09-14" into a date and so on. Keep invalid values, so they count as wrong."""
    values = {}
    for name in model.model_fields:
        value = raw.get(name)
        try:
            values[name] = model.model_validate({name: value}).model_dump()[name]
        except ValidationError:
            values[name] = value
    return values


def print_table(title, results, key):
    print(f"\n{title:<18}{'fields':>7}" + "".join(f"{kind:>12}" for kind in KINDS))
    groups = dict.fromkeys(row[key] for row in results) if key else ["all"]
    for group in groups:
        kinds = Counter(r["result"] for r in results if not key or r[key] == group)
        total = sum(kinds.values())
        print(f"{group:<18}{total:>7}" + "".join(f"{kinds[k] / total:>12.1%}" for k in KINDS))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("method", help="a module in doccheck/ with an extract function")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()
    output = RESULTS / f"{args.method}_{args.split}.csv"
    if args.split == "test" and output.exists():
        raise SystemExit(f"{output} exists. The test set is only run once per method.")

    extract = importlib.import_module(f"doccheck.{args.method}").extract
    models = {t: load_schema(f"schemas/{t}.yaml") for t in ("invoice", "prior_auth")}
    with open(DATA / "manifest.csv") as file:
        documents = [row for row in csv.DictReader(file) if row["split"] == args.split]

    results = []
    start = time.time()
    for number, doc in enumerate(documents, 1):
        print(f"\r{number}/{len(documents)} {doc['id']:<30}", end="", flush=True)
        model = models[doc["doc_type"]]
        answer = json.loads((DATA / "answers" / f"{doc['id']}.json").read_text())
        expected = to_types(model, answer)
        predicted = to_types(model, extract(DATA / "docs" / f"{doc['id']}.pdf", doc["doc_type"]))
        for field in expected:
            results.append({
                "id": doc["id"], "doc_type": doc["doc_type"], "source": doc["source"],
                "condition": doc["condition"], "field": field,
                "result": judge(expected[field], predicted[field]),
                "expected": expected[field], "predicted": predicted[field]})
    seconds = (time.time() - start) / len(documents)

    RESULTS.mkdir(exist_ok=True)
    with open(output, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=results[0])
        writer.writeheader()
        writer.writerows(results)
    print(f"\r{args.method} on {args.split}: {len(documents)} documents, {seconds:.1f} s each")
    print_table("overall", results, None)
    print_table("by condition", results, "condition")
    print_table("by type", results, "doc_type")
    print_table("by field", results, "field")

    empty = [r for r in results if r["expected"] is None]
    made_up = sum(r["result"] == "fabricated" for r in empty)
    print(f"\nFields that were not in the document: {len(empty)}. Made up: {made_up}.")
    print(f"Details saved to {output}")


if __name__ == "__main__":
    main()
