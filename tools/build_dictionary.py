"""Build the seekable Android word pack from the reviewed, sense-aligned TSV."""
import csv
import hashlib
from pathlib import Path
import sqlite3
import unicodedata
from tempfile import TemporaryDirectory

from pack import pack

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "app/src/main/assets"
SOURCE = ROOT / "data/senses.tsv"
PACK = ASSETS / "dictionary.syd"
FIELDS = "id label zh pinyin en ipa ja kana".split()


def normalize(text):
    text = unicodedata.normalize("NFKC", text).lower()
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c
                   for c in text if not c.isspace() and c not in "'’")


def keys(row):
    latin = "".join(c for c in unicodedata.normalize("NFD", row["pinyin"])
                    if not unicodedata.combining(c))
    forms = [row[k] for k in ("zh", "pinyin", "en", "ja", "kana")]
    forms += [latin, *(row.get("aliases") or "").split("|")]
    return sorted({normalize(word) for word in forms} - {""})


def entries():
    with SOURCE.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")
        if reader.fieldnames != FIELDS + ["aliases"]:
            raise ValueError("Unexpected columns")
        for row in reader:
            if None in row or any(not row[f] for f in FIELDS if f != "ipa"):
                raise ValueError(f"Incomplete row {reader.line_num}: {row}")
            yield row


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def stage(destination):
    tmp = destination.with_suffix(".new")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    try:
        db.executescript("""
            PRAGMA user_version = 1;
            PRAGMA foreign_keys = ON;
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
        """)
        with db:
            db.executemany("INSERT INTO metadata VALUES(?, ?)", [
                ("source", "三语词典自编示例"), ("version", "demo-1"),
                ("tsv_sha256", digest(SOURCE))
            ])
            for n, row in enumerate(entries(), 1):
                db.execute("INSERT INTO senses VALUES(?,?,?,?,?,?,?,?,?)",
                           [n] + [row[field] for field in FIELDS])
                db.executemany("INSERT INTO lookup VALUES(?,?)",
                               [(key, n) for key in keys(row)])
        db.execute("VACUUM")
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("SQLite integrity check failed")
        count = db.execute("SELECT count(*) FROM senses").fetchone()[0]
        print(f"{count} senses, {db.execute('SELECT count(*) FROM lookup').fetchone()[0]} index rows")
    finally:
        db.close()
    tmp.replace(destination)


def build(destination=PACK):
    with TemporaryDirectory(dir=ROOT) as folder:
        db = Path(folder) / "staging.db"
        stage(db)
        pack(db, destination)


if __name__ == "__main__":
    build()
