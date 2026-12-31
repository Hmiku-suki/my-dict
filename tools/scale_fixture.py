"""Build a deterministic, multilingual, synthetic v0.2 reference database on disk."""
import argparse
from pathlib import Path
import random
import sqlite3
import string
import zlib

from build_dictionary import ROOT, normalize

OUT = ROOT / "build/scale"
REFERENCE = ROOT / "tools/reference"


def tokens(rng, alphabet, width, count):
    words = set()
    while len(words) < count:
        words.add("".join(rng.choices(alphabet, k=width)))
    words = sorted(words)
    rng.shuffle(words)
    return words


def build_reference(path, size=1_000_000):
    if not 1 <= size <= 1_000_000:
        raise ValueError("fixture size must be between 1 and 1,000,000")
    rng = random.Random(301)
    # Pseudowords only. Each language permutes the two components differently.
    zh = tokens(rng, [chr(0x4e00 + i) for i in range(2100)], 2, 1000)
    en = tokens(rng, string.ascii_lowercase, 4, 1000)
    ja = tokens(rng, [chr(0x5300 + i) for i in range(2200)], 2, 1000)
    kana = tokens(rng, [chr(0x3042 + i) for i in range(80)], 3, 1000)
    latin = tokens(rng, string.ascii_lowercase, 4, 1000)
    marked = [term + "ā" for term in latin]
    if path.exists():
        raise FileExistsError(f"Use a new output directory or reuse {path}")
    with sqlite3.connect(path) as db:
        db.executescript("""
            PRAGMA journal_mode=OFF;
            PRAGMA synchronous=OFF;
            PRAGMA cache_size=-131072;
            PRAGMA temp_store=FILE;
            CREATE TABLE senses(
                ordinal INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL,
                label TEXT NOT NULL, zh TEXT NOT NULL, pinyin TEXT NOT NULL,
                en TEXT NOT NULL, ipa TEXT NOT NULL, ja TEXT NOT NULL, kana TEXT NOT NULL
            );
            CREATE TABLE lookup(
                term TEXT NOT NULL, sense INTEGER NOT NULL REFERENCES senses(ordinal),
                PRIMARY KEY (term, sense)
            ) WITHOUT ROWID;
            CREATE TABLE metadata(name TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO metadata VALUES('source','synthetic-301');
            CREATE TEMP TABLE syllable(i INTEGER PRIMARY KEY, zh, en, ja, kana, py, latin);
        """)
        db.executemany("INSERT INTO syllable VALUES(?,?,?,?,?,?,?)",
                       zip(range(1000), zh, en, ja, kana, marked, latin))
        db.execute("""
            WITH pairs AS (
              SELECT a.i * 1000 + b.i AS n FROM syllable a CROSS JOIN syllable b
              WHERE a.i * 1000 + b.i < ?
            )
            INSERT INTO senses
            SELECT n+1, printf('s%07d',n), '模拟' || h.zh || k.ja || f.zh,
                   h.zh || j.zh, h.py || j.py, e.en || f.en, '/' || e.en || f.en || '/',
                   k.ja || l.ja, k.kana || l.kana
            FROM pairs
            JOIN syllable e ON e.i = n / 1000 JOIN syllable f ON f.i = n % 1000
            JOIN syllable h ON h.i = (n * 70391 % 1000000) / 1000
            JOIN syllable j ON j.i = n * 70391 % 1000
            JOIN syllable k ON k.i = (n * 145861 % 1000000) / 1000
            JOIN syllable l ON l.i = n * 145861 % 1000
        """, (size,))
        print(f"{size:,} senses generated", flush=True)
        db.execute("""
            INSERT INTO lookup
            SELECT zh, ordinal FROM senses
            UNION ALL SELECT pinyin, ordinal FROM senses
            UNION ALL SELECT replace(pinyin,'ā','a'), ordinal FROM senses
            UNION ALL SELECT en, ordinal FROM senses
            UNION ALL SELECT en||'s', ordinal FROM senses
            UNION ALL SELECT ja, ordinal FROM senses
            UNION ALL SELECT kana, ordinal FROM senses
            UNION ALL SELECT ja||'する', ordinal FROM senses
            ORDER BY 1,2
        """)
        db.commit()
        print("Index written, compacting", flush=True)
        db.execute("VACUUM")
        print("Index relations", db.execute("SELECT count(*) FROM lookup").fetchone()[0], flush=True)
    db.close()


def compressed_size(path):
    compressor = zlib.compressobj(9, wbits=-15)
    with path.open("rb") as stream:
        total = sum(len(compressor.compress(block)) for block in iter(lambda: stream.read(1048576), b""))
    return total + len(compressor.flush())


def queries(path, out, runs):
    exact, prefix = [(REFERENCE / name).read_text(encoding="utf8") for name in ("lookup.sql", "prefix.sql")]
    rng = random.Random(73)
    with sqlite3.connect(path) as db, out.open("w", encoding="utf8") as stream:
        size = db.execute("SELECT count(*) FROM senses").fetchone()[0]
        for i in range(runs):
            row = db.execute("SELECT zh, en, ja, kana, pinyin FROM senses WHERE ordinal=?",
                             (rng.randint(1, size),)).fetchone()
            word = normalize(row[i % len(row)])
            for kind, term in (("exact", word), ("prefix", word[:-2]), ("miss", word + "?")):
                hits = db.execute(exact, (term,)).fetchall() or db.execute(prefix, (term,)).fetchall()
                print(kind, term, ",".join(r[0] for r in hits), sep="\t", file=stream)
    db.close()
    lines = out.read_text(encoding="utf-8").splitlines(keepends=True)
    rng.shuffle(lines)
    out.write_text("".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=OUT)
    parser.add_argument("--size", type=int, default=1_000_000)
    parser.add_argument("--runs", type=int, default=3000)
    args = parser.parse_args()
    args.dir.mkdir(parents=True, exist_ok=True)
    path = args.dir / "v02.db"
    build_reference(path, args.size)
    queries(path, args.dir / "queries.tsv", args.runs)
    print("SQLite bytes", path.stat().st_size, "deflate-9 bytes", compressed_size(path))
