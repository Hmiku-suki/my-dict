"""Freeze only concept coordinates in Git. Export the underlying textual evidence with the data."""
import csv
import re
import sqlite3
from contextlib import closing

from build_dictionary import ROOT, normalize
from import_lexicons import selected_record, selections


def evidence(db, row):
    zh, ja = row[2], row[6]
    matches = {}
    for wid, z, j in db.execute("""
            SELECT id,zh,ja FROM lookup JOIN senses ON ordinal=sense
            WHERE term IN (?,?) ORDER BY ordinal""", (normalize(zh), normalize(ja))):
        if wid.startswith("wjz:") and z == zh and ja in re.split(r"[。；、，,;]\s*", j):
            matches["zh-ja"] = wid
        if wid.startswith("wzj:") and j == ja and zh in re.split(r"[。；、，,;]\s*", z):
            matches["ja-zh"] = wid
    return matches


def report(folder):
    with closing(sqlite3.connect(folder / "wordnet.db")) as net, \
            closing(sqlite3.connect(folder / "wiktionary.db")) as wiki, \
            (folder / "concept-review.tsv").open("w", encoding="utf-8") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(["synset", "zh", "ja", "en", "definition", "zh-ja", "ja-zh",
                         "reviewer1", "reviewer2", "decision"])
        dual = 0
        for key, coordinates in selections().items():
            original = net.execute("SELECT id,label,zh,pinyin,en,ipa,ja,kana FROM senses WHERE id=?",
                                   ("wn:" + key,)).fetchone()
            row, _ = selected_record(original, coordinates)
            matches = evidence(wiki, row)
            if not matches:
                raise ValueError(f"No direct evidence remaining for {key}, recheck translations")
            dual += len(matches) == 2
            writer.writerow([key, row[2], row[6], row[4], row[5], matches.get("zh-ja", ""),
                             matches.get("ja-zh", ""), "", "", "pending"])
        print(f"Direct evidence for all selected concepts, both directions for {dual}.")
        return dual


if __name__ == "__main__":
    report(ROOT / "build/lexicon")
