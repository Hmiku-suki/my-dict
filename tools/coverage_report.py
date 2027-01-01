"""Count baseline Japanese-only search keys that now retrieve a Chinese meaning."""
import argparse
from contextlib import closing
from pathlib import Path
import re
import sqlite3

from build_dictionary import ROOT
from trilingual import authored


def measure(old, current):
    # v0.6.1 through v0.8 share the same authored TSV files. Use exact old lookup
    # keys (including readings and spelling aliases), never prefix suggestions.
    extras = {term for _, terms in authored() for term in terms}
    japanese = re.compile("[一-鿿ぁ-ヺ々ー]+")
    with closing(sqlite3.connect(":memory:")) as db:
        for alias, path in [("jm", old / "jmdict.db"), ("cc", old / "cedict.db"),
                            ("wn", old / "wordnet.db"), ("wi", old / "wiktionary.db"),
                            ("new", current / "trilingual.db")]:
            if not path.is_file():
                raise FileNotFoundError(path)
            db.execute(f"ATTACH DATABASE ? AS {alias}", (str(path),))
        db.execute("CREATE TABLE selected(word TEXT PRIMARY KEY) WITHOUT ROWID")
        db.executemany("INSERT INTO selected VALUES(?)", (
            (word,) for word, in db.execute("""SELECT DISTINCT term FROM jm.lookup
            EXCEPT SELECT term FROM cc.lookup EXCEPT SELECT term FROM wn.lookup
            EXCEPT SELECT term FROM wi.lookup""") if word not in extras and japanese.fullmatch(word)))
        total, retained, complete = db.execute("""
            SELECT count(*),sum(kept),sum(ready) FROM (
                SELECT word, max(s.id LIKE 'jm:%') AS kept,
                       max(s.id LIKE 'jm:%' AND s.zh<>'' AND s.en<>'' AND s.ja<>'') AS ready
                FROM selected LEFT JOIN new.lookup AS l ON l.term=word
                    LEFT JOIN new.senses AS s ON s.ordinal=l.sense GROUP BY word
            )""").fetchone()
        if retained != total:
            raise ValueError(f"Lost {total - retained} exact keys")
        print(f"Previously JM-only Japanese keys: {total}, now complete: {complete} "
              f"({complete / total:.2%}), remaining: {total - complete}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="v0.6.1 staging directory")
    parser.add_argument("--current", type=Path, default=ROOT / "build/lexicon")
    args = parser.parse_args()
    measure(args.baseline, args.current)
