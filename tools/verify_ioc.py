"""Verify saved IOC excerpts against the original workbook, outside the Android build."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from fixed_core import SOURCES, records

WORKBOOK_SHA256 = "fb130d0d2431867ca7cf562de385651ea0f7c7515c28d685e715199c97cd5d82"
COLUMNS = (3, 4, 6, 7, 17)


def verify(path):
    if sha256(path.read_bytes()).hexdigest() != WORKBOOK_SHA256:
        raise ValueError("Expected the pinned Multiling IOC 15.2.xlsx")
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = iter(book["List"].values)
        header = next(rows)
        if [header[i] for i in COLUMNS] != [
                "IOC_15.2", "English", "Chinese", "Chinese (Traditional)", "Japanese"]:
            raise ValueError("Unexpected IOC columns")
        taxa = {}
        for number, row in enumerate(rows, 2):
            if row[3] and row[4] and row[17]:
                taxa.setdefault(row[3], []).append([number, *(row[i] for i in COLUMNS)])
    finally:
        book.close()
    count = 0
    for record in records(SOURCES, "id evidence"):
        excerpt = json.loads(record["evidence"]).get("ioc15.2")
        if excerpt is not None:
            if taxa.get(excerpt[1]) != [excerpt]:
                raise ValueError("Missing, ambiguous or mismatched IOC entry for " + record["id"])
            count += 1
    if not count:
        raise ValueError("No saved IOC entries")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    print("Verified IOC rows", verify(parser.parse_args().workbook))
