"""Flag possible sense swaps in the fixed polysemy sample. Never grade by keywords."""
from contextlib import closing
import csv
import sqlite3

from build_dictionary import ROOT
from build_lexicons import OUTPUT


def inspect(db, rows):
    for wid, ja, en, expected, other in rows:
        row = db.execute("SELECT zh FROM senses WHERE id=? AND ja=? AND en=?", (wid, ja, en)).fetchone()
        if not row or not row[0]:
            raise ValueError("Missing or changed contrast sense: " + wid)
        correct = any(t in row[0] for t in expected.split("|"))
        cross = any(t in row[0] for t in other.split("|"))
        if not correct or cross:
            yield wid, ja, en, row[0], correct, cross


if __name__ == "__main__":
    with closing(sqlite3.connect((OUTPUT / "trilingual.db").as_uri() + "?mode=ro", uri=True)) as db:
        with (ROOT / "data/eval/contrast-v09.tsv").open(encoding="utf-8") as stream:
            rows = list(csv.reader(stream, delimiter="\t"))[1:]
        warnings = list(inspect(db, rows))
        for warning in warnings:
            print(*warning, sep="\t")
        print(len(warnings), "flags from", len(rows), "senses")
