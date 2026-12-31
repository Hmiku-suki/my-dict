"""Run the v0.2 SQLite reference on the same shuffled synthetic queries as the packed reader."""
import argparse
from pathlib import Path
import sqlite3
from time import perf_counter_ns

from scale_fixture import OUT, REFERENCE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=OUT)
    args = parser.parse_args()
    exact, prefix = [(REFERENCE / name).read_text(encoding="utf-8")
                     for name in ("lookup.sql", "prefix.sql")]
    lines = (args.dir / "queries.tsv").read_text(encoding="utf-8").splitlines()
    queries = [line.split("\t") for line in lines]
    db = sqlite3.connect((args.dir / "v02.db").resolve().as_uri() + "?mode=ro", uri=True)
    db.execute("PRAGMA cache_size=-1024")
    times = {}
    try:
        for run in range(4):
            for kind, key, expected in queries:
                start = perf_counter_ns()
                rows = db.execute(exact, (key,)).fetchall() or db.execute(prefix, (key,)).fetchall()
                elapsed = perf_counter_ns() - start
                if ",".join(row[0] for row in rows) != expected:
                    raise ValueError(f"Reference mismatch for {key}")
                if run:
                    times.setdefault(kind, []).append(elapsed)
        for name, samples in times.items():
            samples.sort()
            p50, p95 = (samples[(len(samples)-1) * p // 100] / 1000 for p in (50, 95))
            print(f"SQLite {sqlite3.sqlite_version} {name} {len(samples)} lookups "
                  f"p50 {p50:.1f} us p95 {p95:.1f} us")
    finally:
        db.close()


if __name__ == "__main__":
    main()
