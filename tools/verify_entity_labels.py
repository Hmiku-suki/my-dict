"""Compare all packaged names with the pinned CC0 Parquet label snapshots.

Only this independent source check requires DuckDB. Normal builds use gzip.
"""
import argparse
from pathlib import Path

from build_dictionary import digest
from whole_coverage import LABELS

ROOT = ("https://huggingface.co/datasets/permutans/wikidata-labels/resolve/"
        "51005b1a1495beae6371838584ad73eaf170ebc9/")
FILES = {
    "wden0.parquet": ("en/part-0-of-2.parquet", "a8f8c0099165f170a681958a2e2ee42a994128b985cd0a36e08be708395f65cc"),
    "wden1.parquet": ("en/part-1-of-2.parquet", "b418a70d1d7b1120e1f6a9308c97a438cb093b49e1cd598053b3e056581c62be"),
    "wdja.parquet": ("ja/part-0-of-1.parquet", "bb44de5fae80819a3017fd8356b3cdf6bbf8e4e6b2ae9fb873f28613b1f9db80"),
    "wdzh.parquet": ("zh/part-0-of-1.parquet", "7a96d3968470c5bd2f23b4b581c5ec39bce84a97562904e854dff28d664a2636"),
}


def verify(folder):
    import duckdb

    for name, (path, sha) in FILES.items():
        file = folder / name
        if not file.is_file() or digest(file) != sha:
            raise ValueError(f"Expected {file} from {ROOT + path} with SHA-256 {sha}")
    with duckdb.connect(config={"threads": 2, "memory_limit": "2GB"}) as db:
        db.execute("""CREATE TEMP TABLE frozen AS SELECT * FROM read_csv(
                   ?, delim='\t', quote='', header=true, all_varchar=true)""", [str(LABELS)])
        count, unique = db.execute("SELECT count(*), count(DISTINCT id) FROM frozen").fetchone()
        if not count or count != unique:
            raise ValueError("Empty or duplicated entity IDs")
        for lang in ("zh", "en", "ja"):
            inputs = [str(folder / name) for name in FILES if name.startswith("wd" + lang)]
            mismatch = db.execute(f"""SELECT id, {lang} FROM frozen
                  EXCEPT SELECT id, value FROM read_parquet(?) LIMIT 1""", [inputs]).fetchone()
            if mismatch:
                raise ValueError(f"Missing {lang} label for {mismatch}")
            print(f"{lang} verified for all {count} entities", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    verify(cli.parse_args().folder)
