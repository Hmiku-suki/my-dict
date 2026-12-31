"""Compare every record and posting with the staging database using a bounded-memory decoder."""
from io import BytesIO
import json
import sqlite3
import zlib
from pack import HEADER, U32


def integer(data):
    return U32.unpack(data.read(4))[0]


def number(stream):
    value = 0
    for shift in range(0, 29, 7):
        byte = stream.read(1)[0]
        value |= (byte & 127) << shift
        if byte < 128:
            return value
    raise ValueError("Invalid varint")


def verify(database, source):
    db = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        with source.open("rb") as file:
            verify_stream(db, file)
    finally:
        db.close()


def verify_stream(db, file):
    magic, groups, senses, per_block, directory, length = HEADER.unpack(file.read(HEADER.size))
    if magic != b"SYD1" or senses != db.execute("SELECT count(*) FROM senses").fetchone()[0]:
        raise ValueError("Header mismatch")
    file.seek(directory)
    catalog = zlib.decompress(file.read())
    if len(catalog) != length:
        raise ValueError("Directory length mismatch")
    info = BytesIO(catalog)
    blocks = groups + (senses + per_block - 1) // per_block
    offsets = [integer(info) for _ in range(blocks + 1)]
    if offsets[0] != HEADER.size or offsets[-1] != directory:
        raise ValueError("Invalid block offsets")
    anchors = [info.read(number(info)) for _ in range(groups)]
    seed = info.read(integer(info))
    terms = db.execute("SELECT CAST(term AS BLOB),sense FROM lookup ORDER BY term,sense")
    rows = db.execute("SELECT id,label,zh,pinyin,en,ipa,ja,kana FROM senses ORDER BY ordinal")
    for b in range(blocks):
        file.seek(offsets[b])
        size = integer(file)
        blob = file.read(offsets[b + 1] - offsets[b] - 4)
        if b >= groups and seed:
            inflater = zlib.decompressobj(zdict=seed)
            raw = inflater.decompress(blob) + inflater.flush()
            if not inflater.eof:
                raise ValueError("Incomplete compressed record block")
        else:
            raw = zlib.decompress(blob)
        if len(raw) != size:
            raise ValueError(f"Block {b} size mismatch")
        data = BytesIO(raw)
        if b < groups:
            anchor = anchors[b]
            count = integer(data)
            lanes = [data.read(count) for _ in range(4)]
            key = b""
            for n, parts in enumerate(zip(*lanes)):
                shared, added = number(data), number(data)
                key = key[:shared] + data.read(added)
                ordinal = int.from_bytes(bytes(parts), 'big') + 1
                if (not n and key != anchor) or next(terms, None) != (key, ordinal):
                    raise ValueError(f"Index mismatch at block {b}, posting {n}")
        else:
            for _ in range(min(per_block, senses - (b - groups) * per_block)):
                row = tuple(data.read(number(data)).decode().split("\0"))
                if next(rows, None) != row:
                    raise ValueError(f"Sense mismatch in block {b}")
        if data.read(1):
            raise ValueError(f"Unexpected trailing bytes at block {b}")
    if next(rows, None) or next(terms, None):
        raise ValueError("Missing records")
    if json.loads(info.read()) != dict(db.execute("SELECT name,value FROM metadata")):
        raise ValueError("Source metadata mismatch")


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    verify(args.database, args.source)
    print("All index entries, sense fields and source metadata match.")
