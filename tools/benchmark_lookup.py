"""Measure warm SQLite queries with the APK's SQL. Run outside the Android app."""
import argparse
from pathlib import Path
import random
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from build_dictionary import ASSETS, DB


def fixture(path, copies):
    # Clone the real schema, then add numbered copies of each sense and its aliases.
    # Insert in primary-key order to model a compacted read-only dictionary.
    db = sqlite3.connect(path)
    db.execute("ATTACH DATABASE ? AS sample", (str(DB),))
    for (ddl,) in db.execute("SELECT sql FROM sample.sqlite_master WHERE type='table'"):
        db.execute(ddl)
    size = db.execute("SELECT count(*) FROM sample.senses").fetchone()[0]
    with db:
        db.execute("CREATE TEMP TABLE suffix(n INTEGER PRIMARY KEY, suffix TEXT)")
        db.executemany("INSERT INTO suffix VALUES(?,?)", ((i, f"{i:06d}") for i in range(copies)))
        db.execute("""
            INSERT INTO senses
            SELECT ordinal + n * ?, id || suffix, label, zh, pinyin, en, ipa, ja, kana
            FROM suffix CROSS JOIN sample.senses
        """, (size,))
        db.execute("""
            INSERT INTO lookup
            SELECT term || suffix, sense + n * ? FROM sample.lookup CROSS JOIN suffix
            ORDER BY 1,2
        """, (size,))
    terms = [row[0] for row in db.execute("SELECT DISTINCT term FROM sample.lookup")]
    count = db.execute("SELECT count(*) FROM lookup").fetchone()[0]
    print(f"SQLite {sqlite3.sqlite_version} | {size * copies:,} senses | {count:,} keys"
          f" | {path.stat().st_size:,} bytes")
    db.close()
    return terms


def measure(fn, queries):
    for term in queries[:200]:
        fn(term)
    samples = []
    for term in queries:
        start = perf_counter_ns()
        fn(term)
        samples.append(perf_counter_ns() - start)
    samples.sort()
    return tuple(samples[int((len(samples) - 1) * p)] / 1000 for p in (0.50, 0.95))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--copies", type=int, default=2000)
    parser.add_argument("--runs", type=int, default=3000)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--baseline", type=Path, help="Original v0.1 lookup.sql for comparison")
    args = parser.parse_args()
    if min(args.copies, args.runs, args.rounds) < 1:
        parser.error("copies, runs and rounds must be positive")
    exact, prefix = [(ASSETS / name).read_text(encoding="utf-8")
                     for name in ("lookup.sql", "prefix.sql")]
    rng = random.Random(1)
    with TemporaryDirectory() as folder:
        path = Path(folder) / "fixture.db"
        terms = fixture(path, args.copies)
        db = sqlite3.connect(path)
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA cache_size=-2048")

        def current(key):
            return db.execute(exact, (key,)).fetchall() or db.execute(prefix, (key,)).fetchall()

        variants = {"current": current}
        if args.baseline:
            old = args.baseline.read_text(encoding="utf-8")
            variants["v0.1"] = lambda key: db.execute(old, (key, key)).fetchall()

        exacts = [rng.choice(terms) + f"{rng.randrange(args.copies):06d}" for _ in range(args.runs)]
        cases = {"exact": exacts, "prefix": [q[:-2] for q in exacts],
                 "miss": [q + "?" for q in exacts]}
        print(f"p50 / p95 microseconds, median of {args.rounds} rounds x {args.runs} lookups"
              " per case, warm SQL + row fetch only")
        for name, queries in cases.items():
            results = {variant: [] for variant in variants}
            for r in range(args.rounds):
                # Alternate execution order and identical query lists across variants.
                order = list(variants) if r % 2 == 0 else list(reversed(variants))
                for variant in order:
                    results[variant].append(measure(variants[variant], queries))
            for variant, rounds in results.items():
                p50, p95 = map(median, zip(*rounds))
                print(f"{name:7} {variant:8} {p50:.1f} / {p95:.1f}")
        db.close()


if __name__ == "__main__":
    main()
