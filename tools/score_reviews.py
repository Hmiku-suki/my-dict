"""Compare independent copies of the review tables. Do not score incomplete work as correct."""
import argparse
from collections import Counter
import csv
from pathlib import Path

RATINGS = ("首个正确排名", "错误对译", "有效三语")
FILES = ("queries-zh", "queries-en", "queries-ja", "concepts")


def read(file, concepts):
    key = "编号" if concepts else "查询"
    fields = ("结论",) if concepts else RATINGS
    rows = {}
    with file.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            name = row[key]
            if not name or name in rows or None in row or None in row.values():
                raise ValueError(f"{file}: invalid row or duplicate {name}")
            votes = tuple(row.pop(field).strip() for field in fields)
            row.pop("备注")
            if concepts:
                valid = votes[0] in ("", "通过", "修订", "撤下", "待定")
            else:
                rank, error, tri = votes
                valid = rank in ("", "0", "1", "2", "3", "待定") and all(
                    v in ("", "是", "否", "待定") for v in (error, tri))
                if rank in ("1", "2", "3") and not row[f"第{rank}条"]:
                    valid = False
                if rank == "0" and tri == "是":
                    valid = False
            if not valid:
                raise ValueError(f"{file}: invalid rating for {name}")
            rows[name] = (row, votes)
    return rows


def compare(reference, first, second):
    if first.keys() != reference.keys() or second.keys() != reference.keys():
        raise ValueError("Missing or extra queries, check package versions")
    counts = Counter(total=len(reference))
    for name, (card, _) in reference.items():
        left, right = first[name], second[name]
        if left[0] != card or right[0] != card:
            raise ValueError(f"Content changed for {name}, check package versions")
        votes = left[1] + right[1]
        if "" in votes:
            counts["pending"] += 1
        elif "待定" in votes or left[1] != right[1]:
            counts["adjudicate"] += 1
            print("需复核", name, *votes, sep="\t")
        else:
            counts["agreed"] += 1
            if len(left[1]) == 1:
                counts[left[1][0]] += 1
            else:
                rank, error, tri = left[1]
                counts["top3"] += rank != "0"
                counts["error"] += error == "是"
                counts["trilingual"] += tri == "是"
    return counts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("reference", "first", "second"):
        cli.add_argument(key, type=Path)
    cli.add_argument("--extra", action="store_true", help="Include the separate 100 queries per language")
    args = cli.parse_args()
    locations = [args.reference, args.first, args.second]
    if len({p.resolve() for p in locations}) != 3:
        cli.error("Use the original template and two separate review folders")
    extra = ("extra-zh", "extra-en", "extra-ja") if args.extra else ()
    for name in FILES + extra:
        data = [read(folder / (name + ".tsv"), name == "concepts") for folder in locations]
        expected = 500 if name == "concepts" else (100 if name in extra else 1000)
        if len(data[0]) != expected:
            raise ValueError(f"Expected {expected} rows for {name}")
        result = compare(*data)
        print(name, dict(result))
        if result["agreed"] == expected and name != "concepts":
            for label in ("top3", "error", "trilingual"):
                print(label, f"{result[label]/expected:.1%}")


if __name__ == "__main__":
    main()
