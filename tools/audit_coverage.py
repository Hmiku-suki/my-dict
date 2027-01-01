"""Check every original field and posting against a previous version, then export the evidence and backlog."""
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
from direct_phrases import PATH as DIRECT, phrases
from review_kit import clean
from web_terms import translation_tables


def audit(db, changes, stats, since_v08=False):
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
    expressions = list(phrases())
    if current != old + len(expressions) or old != same:
        raise ValueError("Missing or changed original records")
    last = db.execute("SELECT max(ordinal) FROM old.senses").fetchone()[0]
    actual = db.execute("SELECT * FROM main.senses WHERE ordinal>? ORDER BY ordinal", (last,)).fetchall()
    expected = [(i, *r) for i, (_, _, r, _) in enumerate(expressions, last + 1)]
    if actual != expected or Counter(src.split(":")[0] for src, *_ in expressions) != stats["direct"]:
        raise ValueError("Unexpected direct expression")
    expected_keys = {(t, i) for i, (*_, terms) in enumerate(expressions, last + 1) for t in terms}
    if set(db.execute("SELECT * FROM main.lookup WHERE sense>?", (last,))) != expected_keys:
        raise ValueError("Unexpected direct expression posting")
    # Only the verified direct phrases may add entries to old lists.
    for query in ("""SELECT * FROM old.lookup EXCEPT SELECT * FROM main.lookup LIMIT 1""",
                  """SELECT term FROM (SELECT * FROM main.lookup WHERE sense<=(SELECT max(ordinal) FROM old.senses)
                                       EXCEPT SELECT * FROM old.lookup)
                     INTERSECT SELECT term FROM old.lookup LIMIT 1"""):
        if db.execute(query).fetchone():
            raise ValueError("Changed a pre-existing posting list")
    count = db.execute("SELECT count(*) FROM edits JOIN main.senses USING(id)").fetchone()[0]
    completed = db.execute("SELECT count(*) FROM old.senses WHERE zh<>'' AND en<>'' AND ja<>''").fetchone()[0]
    target = stats["coverage"]["jm_supplement" if since_v08 else "added"]
    if count != target or completed + count + len(expressions) != stats["complete"]:
        raise ValueError("Coverage does not match manifest")
    print(f"Verified {same} original records, all old postings, {count} changed fields and {len(expressions)} direct phrases.")


def audit_v1(baseline, folder, stats, titles, tables):
    """Replay the upgrade on a private v0.9 copy. Compare every field and index entry."""
    from tempfile import TemporaryDirectory
    from shutil import copyfile
    from trilingual import local_hashes, upgrade
    from fill_gaps import gaps

    previous = json.loads((baseline / "assets/manifest.json").read_text(encoding="utf-8"))
    current = json.loads((folder / "assets/manifest.json").read_text(encoding="utf-8"))
    local = local_hashes()
    if (current["local"] != local or current["sources"] != previous["sources"]
            or previous["stats"]["trilingual"]["records"] != 898464
            or any(local.get(k) != v for k, v in previous["local"].items())):
        raise ValueError("Expected matching v0.9 sources and v1.0 inputs")
    with TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / "expected.db"
        copyfile(baseline / "trilingual.db", path)
        with closing(sqlite3.connect(path.resolve().as_uri(), uri=True)) as db:
            db.execute("PRAGMA cache_size=-131072")
            with db:
                db.executemany("INSERT OR REPLACE INTO metadata VALUES(?,?)", local.items())
                replay = upgrade(db, titles, tables)
                replay["remaining"] = dict(gaps(db))
            if replay != stats["v1"]:
                raise ValueError("Audit totals differ")
            db.execute("ATTACH DATABASE ? AS actual", ((folder / "trilingual.db").resolve().as_uri() + "?mode=ro",))
            for table in ("metadata", "senses", "lookup"):
                for a, b in (("main", "actual"), ("actual", "main")):
                    if db.execute(f"SELECT * FROM {a}.{table} EXCEPT SELECT * FROM {b}.{table} LIMIT 1").fetchone():
                        raise ValueError("Unexpected difference in " + table)
            if db.execute("SELECT count(*),sum(zh<>'' AND en<>'' AND ja<>'') FROM senses").fetchone() != (
                    stats["records"], stats["complete"]):
                raise ValueError("Coverage mismatch")
    print("Verified v0.9 upgrade, every field, posting and metadata row.", stats["v1"])


def export(baseline, folder=OUTPUT, sources=SOURCE):
    def read(name):
        with (folder / name).open(encoding="utf-8", newline="") as stream:
            yield from csv.reader(stream, delimiter="\t")

    assets = folder / "assets"
    manifest = json.loads((assets / "manifest.json").read_text(encoding="utf-8"))
    stats = manifest["stats"]["trilingual"]
    if "v1" in stats:
        from web_terms import entities, translation_tables
        return audit_v1(baseline, folder, stats, entities(sources), translation_tables(sources))
    header, *changes = read("coverage.tsv")
    with closing(sqlite3.connect((folder / "trilingual.db").as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS old", ((baseline.resolve() / "trilingual.db").as_uri() + "?mode=ro",))
        since_v08 = db.execute("SELECT 1 FROM old.metadata WHERE name='jm-zh-v08.tsv'").fetchone() is not None
        if since_v08:
            with (ROOT / "data/jm-zh-v09.tsv").open(encoding="utf-8") as stream:
                ids = {r["id"] for r in csv.DictReader(stream, delimiter="\t")}
            changes = [r for r in changes if r[0] in ids]
        audit(db, changes, stats, since_v08)
        jm = Counter(r[3] for r in changes if r[0].startswith("jm:"))
        print("JM additions", dict(jm))
        coverage = stats["coverage"]
        expected = coverage["jm_supplement"] if since_v08 else coverage["jm_before"] - coverage["jm_after"]
        if sum(jm.values()) != expected:
            raise ValueError("JM backlog mismatch")
        titles = ROOT / "data/evidence/zhwiki-v09.tsv"
        with titles.open(encoding="utf-8") as stream:
            links = [(r["id"], r["entity"]) for r in csv.DictReader(stream, delimiter="\t")]
        if sorted(links) != sorted((r[0], r[4]) for r in changes if r[3] == "zh_title"):
            raise ValueError("Chinese title evidence does not match")
        urls = {f"we:{line}:{group}": "https://en.wiktionary.org/wiki/" + quote(en.replace(" ", "_"))
                for line, group, en, _, _ in translation_tables(sources)} if any(r[4].startswith("we:") for r in changes) else {}
        with ZipFile(folder / "coverage.zip", "w", compression=ZIP_DEFLATED) as bundle:
            for path in sorted((assets / "licenses").iterdir()):
                bundle.write(path, "licenses/" + path.name)
            bundle.write(assets / "manifest.json", "manifest.json")
            bundle.write(ROOT / "docs/v0.9.md", "README.md")
            bundle.write(DIRECT, DIRECT.name)
            bundle.write(titles, titles.name)
            with bundle.open("uncertain.tsv", "w") as raw, TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
                table = csv.writer(text, delimiter="\t")
                table.writerow(["id", "method", "ja", "en", "zh"])
                for wid, _, zh, method, _ in changes:
                    if method in {"tentative", "disputed"}:
                        ja, en = db.execute("SELECT ja,en FROM senses WHERE id=?", (wid,)).fetchone()
                        table.writerow(map(clean, [wid, method, ja, en, zh]))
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
    cli.add_argument("baseline", type=Path, help="directory containing the previous trilingual.db (v0.9 for v1)")
    cli.add_argument("--source", type=Path, default=SOURCE)
    args = cli.parse_args()
    export(args.baseline, sources=args.source)
