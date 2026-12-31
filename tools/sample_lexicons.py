"""Draw repeatable queries from the three real staging databases for Benchmark.kt."""
import random
import sqlite3

from build_dictionary import entries, keys, normalize
from build_lexicons import OUTPUT
from build_phrases import expressions

SAMPLES = {
    "cedict": ("zh", "zh", "／"),
    "jmdict": ("ja", "ja", "【"),
    "wordnet": ("en", "en", ", "),
}


def main():
    rng = random.Random(2026)
    connections = {}
    queries = []
    hand = [(item["id"], keys(item)) for item in entries()]
    try:
        for name, (language, column, sep) in SAMPLES.items():
            path = OUTPUT / (name + ".db")
            db = connections[name] = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
            # First headword of each randomly selected record. Only use indexable spellings.
            seen = set()
            numbers = list(range(1, db.execute("SELECT count(*) FROM senses").fetchone()[0] + 1))
            rng.shuffle(numbers)
            for n in numbers:
                value = db.execute(f"SELECT {column} FROM senses WHERE ordinal=?", (n,)).fetchone()[0]
                word = value.split(sep)[0].split("、")[0].split("；")[0]
                term = normalize(word)
                if not term or term in seen or len(word) > 60 or "\t" in word:
                    continue
                if db.execute("SELECT 1 FROM lookup WHERE term=? AND sense=?", (term, n)).fetchone():
                    seen.add(term)
                    queries.append((language, word))
                if len(seen) == 1000:
                    break
            if len(seen) != 1000:
                raise ValueError(f"Insufficient sample in {name}")
        hand.extend((record[0], terms) for record, terms in expressions())
        connections["wiktionary"] = sqlite3.connect((OUTPUT / "wiktionary.db").as_uri() + "?mode=ro", uri=True)
        rng.shuffle(queries)
        with (OUTPUT / "queries.tsv").open("w", encoding="utf-8") as file:
            for language, word in queries:
                term = normalize(word)
                ids = [identifier for identifier, terms in hand if term in terms]
                for db in connections.values():
                    ids.extend(row[0] for row in db.execute(
                        "SELECT id FROM lookup JOIN senses ON sense=ordinal WHERE term=?", (term,)))
                file.write(f"{language}\t{word}\t{','.join(sorted(ids))}\n")
    finally:
        for db in connections.values():
            db.close()


if __name__ == "__main__":
    main()
