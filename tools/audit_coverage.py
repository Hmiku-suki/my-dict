"""Check every original field and posting against v0.7, then export the evidence and backlog."""
import argparse
from collections import Counter
from contextlib import closing
import csv
from io import TextIOWrapper
import json
from pathlib import Path
import sqlite3
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile

from build_lexicons import OUTPUT, ROOT, SOURCE
from review_kit import clean
from web_terms import translation_tables


def audit(db, changes, stats):
    db.execute("CREATE TEMP TABLE edits(id TEXT PRIMARY KEY,field TEXT,value TEXT)")
    db.executemany("INSERT INTO edits VALUES(?,?,?)", (r[:3] for r in changes))
    old = db.execute("SELECT count(*) FROM old.senses").fetchone()[0]
    current = db.execute("SELECT count(*) FROM main.senses").fetchone()[0]
    same = db.execute("""SELECT count(*) FROM old.senses a JOIN main.senses b USING(ordinal,id)
        LEFT JOIN edits e ON a.id=e.id
        WHERE b.label=a.label||CASE WHEN a.id GLOB 'wn:*' AND e.id IS NOT NULL THEN ' · 补译' ELSE '' END
        AND a.pinyin=b.pinyin AND a.ipa=b.ipa AND a.kana=b.kana
        AND CASE WHEN e.field='zh' THEN a.zh='' AND e.value=b.zh AND b.zh<>'' ELSE a.zh=b.zh END
        AND CASE WHEN e.field='ja' THEN a.ja='' AND e.value=b.ja AND b.ja<>'' ELSE a.ja=b.ja END
        AND CASE WHEN e.field='en' THEN a.en='' AND e.value=b.en AND b.en<>'' ELSE a.en=b.en END
        AND (e.id IS NULL OR (b.zh<>'' AND b.ja<>'' AND b.en<>''))""").fetchone()[0]
    if old != current or old != same:
        raise ValueError("Missing or changed original records")
    # Each pre-existing exact list must have the same ordinals. A new key may have multiple senses.
    for query in ("""SELECT * FROM old.lookup EXCEPT SELECT * FROM main.lookup LIMIT 1""",
                  """SELECT term FROM (SELECT * FROM main.lookup EXCEPT SELECT * FROM old.lookup)
                     INTERSECT SELECT term FROM old.lookup LIMIT 1"""):
        if db.execute(query).fetchone():
            raise ValueError("Changed a pre-existing posting list")
    count = db.execute("SELECT count(*) FROM edits JOIN main.senses USING(id)").fetchone()[0]
    completed = db.execute("SELECT count(*) FROM old.senses WHERE zh<>'' AND en<>'' AND ja<>''").fetchone()[0]
    if count != stats["coverage"]["added"] or completed + count != stats["complete"]:
        raise ValueError("Coverage does not match manifest")
    print(f"Verified {same} original records, all old posting lists and {count} changed fields.")


def export(baseline, folder=OUTPUT, sources=SOURCE):
    def read(name):
        with (folder / name).open(encoding="utf-8", newline="") as stream:
            yield from csv.reader(stream, delimiter="\t")

    assets = folder / "assets"
    manifest = json.loads((assets / "manifest.json").read_text(encoding="utf-8"))
    stats = manifest["stats"]["trilingual"]
    header, *changes = read("coverage.tsv")
    with closing(sqlite3.connect((folder / "trilingual.db").as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS old", ((baseline.resolve() / "trilingual.db").as_uri() + "?mode=ro",))
        audit(db, changes, stats)
        jm = Counter(r[3] for r in changes if r[0].startswith("jm:"))
        print("JM additions", dict(jm))
        if sum(jm.values()) != stats["coverage"]["jm_before"] - stats["coverage"]["jm_after"]:
            raise ValueError("JM backlog mismatch")
        urls = {f"we:{line}:{group}": "https://en.wiktionary.org/wiki/" + quote(en.replace(" ", "_"))
                for line, group, en, _, _ in translation_tables(sources)}
        with ZipFile(folder / "coverage.zip", "w", compression=ZIP_DEFLATED) as bundle:
            for path in sorted((assets / "licenses").iterdir()):
                bundle.write(path, "licenses/" + path.name)
            bundle.write(assets / "manifest.json", "manifest.json")
            bundle.write(ROOT / "docs/v0.8.md", "README.md")
            with bundle.open("coverage.tsv", "w") as raw, TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
                table = csv.writer(text, delimiter="\t")
                table.writerow([*header, "zh", "en", "ja", "url"])
                for row in changes:
                    evidence = row[4]
                    url = ""
                    if evidence.startswith("we:"):
                        url = urls[evidence]
                    elif evidence.startswith("Q"):
                        url = "https://www.wikidata.org/wiki/" + evidence
                    result = db.execute("SELECT zh,en,ja FROM senses WHERE id=?", (row[0],)).fetchone()
                    table.writerow(map(clean, [*row, *result, url]))
            for name in ("gaps.tsv", "jm-pending.tsv"):
                with bundle.open(name, "w") as raw, TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
                    table = csv.writer(text, delimiter="\t")
                    for row in read(name):
                        table.writerow(map(clean, row))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("baseline", type=Path, help="directory containing the v0.7 trilingual.db")
    cli.add_argument("--source", type=Path, default=SOURCE)
    args = cli.parse_args()
    export(args.baseline, sources=args.source)
