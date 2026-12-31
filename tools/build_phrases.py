"""Compile the original contrastive usage notes and expressions for every APK."""
import csv
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path
from build_dictionary import ASSETS, ROOT, create_tables, digest, normalize
from pack import pack
from verify_pack import verify

FILE = ROOT / "data/phrases.tsv"


def expressions():
    with FILE.open(encoding="utf-8") as file:
        reader = csv.reader(file, delimiter="\t")
        if next(reader) != "id kind zh ja kana en note aliases".split():
            raise ValueError("Invalid phrase header")
        for line, fields in enumerate(reader, 2):
            if len(fields) == 7:
                fields.append("")
            if len(fields) != 8 or not all(fields[:7]):
                raise ValueError(f"Bad phrase at line {line}")
            code, kind, zh, ja, kana, en, note, aliases = fields
            words = [zh, ja, kana, en, *aliases.split("|")]
            yield ("expr:" + code, kind + " · " + note, zh, "", en, "", ja, kana), sorted(
                {normalize(w) for w in words} - {""})


def build():
    with TemporaryDirectory() as folder:
        db = Path(folder) / "phrases.db"
        with closing(sqlite3.connect(db)) as con, con:
            create_tables(con)
            con.execute("INSERT INTO metadata VALUES('phrases_sha256', ?)", (digest(FILE),))
            for i, (row, keys) in enumerate(expressions(), 1):
                con.execute("INSERT INTO senses VALUES(?,?,?,?,?,?,?,?,?)", (i, *row))
                con.executemany("INSERT INTO lookup VALUES(?,?)", [(key, i) for key in keys])
        path = ASSETS / "phrases.syd"
        pack(db, path)
        verify(db, path)


if __name__ == "__main__":
    build()
