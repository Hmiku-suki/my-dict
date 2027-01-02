"""Project all approved sources into one address space, preserving stable sense IDs."""
from contextlib import closing
import json
import sqlite3

from align import augment
from build_dictionary import ROOT, FIELDS, create_tables, digest, entries, keys
from build_phrases import expressions
from fill_gaps import fill
from direct_phrases import append_phrases
from pack import pack
from verify_pack import verify


def local_hashes():
    names = ("senses.tsv", "phrases.tsv", "concepts.tsv", "jm-zh.tsv", "wikidata-names.tsv", "jm-zh-v08.tsv", "wn-zh-v08.tsv", "jm-zh-v09.tsv", "direct-phrases.tsv",
             "sense-fixes-v1.tsv", "expressions-v1.tsv", "links-v1.tsv.gz", "errata-v1.tsv",
             "search-links.tsv.gz", "search-entries.tsv", "evidence/search-sources.tsv.gz",
             "whole-links.tsv.gz", "entity-labels.tsv.gz", "evidence/whole-sources.tsv.gz", "word-before-name.tsv",
             "core-completions.tsv.gz", "evidence/core-sources.tsv.gz", "evidence/core-conflicts.tsv",
             "evidence/core-corrections.tsv", "evidence/Unicode-3.0.txt")
    return {name: digest(ROOT / "data" / name) for name in names}


def authored():
    for row in entries():
        yield tuple(row[f] for f in FIELDS), keys(row)
    yield from expressions()


def upgrade(db, entities, tables):
    import errata_v1
    import parallel_terms
    import expressions_v1
    import lexical_v1
    import sense_fixes
    import terms_v1
    import search_links
    import whole_coverage
    import fixed_core

    fixes = sense_fixes.apply(db)
    links = lexical_v1.apply(db)
    expressions_stats = expressions_v1.apply(db)
    parallel = parallel_terms.apply(db, tables)
    terms = terms_v1.apply(db, entities)
    errata = errata_v1.apply(db)
    search = search_links.apply(db)
    whole = whole_coverage.apply(db)
    fixed = fixed_core.apply(db)
    return dict(fixed=fixed, whole=whole, search=search, errata=errata, fixes=fixes, links=links, expressions=expressions_stats, parallel=parallel, terms=terms)


def remaining(db, output):
    from fill_gaps import gaps, writer
    import csv

    path = output / "gaps.tsv"
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream, delimiter="\t")
        header = next(rows)
        conflicts = {r[0] for r in rows if r[2] == "conflict"}
    with path.open("w", encoding="utf-8", newline="") as stream:
        table = writer(stream)
        table.writerow(header)
        return dict(gaps(db, table, conflicts))


def integrate(output, assets, folder, proposals, sources):
    path = output / "trilingual.db"
    path.unlink(missing_ok=True)
    with closing(sqlite3.connect(path)) as db:
        create_tables(db)
        db.execute("PRAGMA cache_size = -131072")
        with db:
            db.executemany("INSERT INTO metadata VALUES(?,?)", local_hashes().items())
            db.executemany("INSERT INTO metadata VALUES(?,?)", (
                (name, json.dumps(info, sort_keys=True)) for name, info in sources.items()
                if name.startswith(("enwiktionary-", "jawiki-"))))
            for number, (row, terms) in enumerate(authored(), 1):
                db.execute("INSERT INTO senses VALUES(?,?,?,?,?,?,?,?,?)", (number, *row))
                db.executemany("INSERT INTO lookup VALUES(?,?)", [(term, number) for term in terms])
        for name in ("wordnet", "cedict", "jmdict", "wiktionary"):
            db.execute("ATTACH DATABASE ? AS src", (str(output / (name + ".db")),))
            with db:
                offset = db.execute("SELECT MAX(ordinal) FROM main.senses").fetchone()
                db.execute("INSERT INTO main.metadata SELECT * FROM src.metadata")
                db.execute("""INSERT INTO main.senses
                    SELECT ordinal+?,id,label,zh,pinyin,en,ipa,ja,kana FROM src.senses ORDER BY ordinal""", offset)
                db.execute("INSERT INTO main.lookup SELECT term,sense+? FROM src.lookup ORDER BY term,sense", offset)
            db.execute("DETACH DATABASE src")
        with db:
            linked = augment(db, output / "alignments.tsv")
        with db:
            coverage = fill(db, output, folder, proposals)
            direct = append_phrases(db)
        from web_terms import entities, translation_tables
        with db:
            v1 = upgrade(db, entities(folder), translation_tables(folder))
            v1["remaining"] = remaining(db, output)
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Combined database failed integrity check")
        total, complete = db.execute("SELECT count(*),sum(zh<>'' AND en<>'' AND ja<>'') FROM senses").fetchone()
        postings, terms = db.execute("SELECT count(*),count(DISTINCT term) FROM lookup").fetchone()
    from fixed_core import validate_totals
    validate_totals(total, complete, v1)
    dest = assets / "trilingual.syd"
    pack(path, dest)
    verify(path, dest)
    return dict(records=total, complete=complete, keys=terms, postings=postings, filled=linked, coverage=coverage, direct=direct, v1=v1, bytes=dest.stat().st_size)
