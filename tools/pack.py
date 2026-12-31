"""Stream a read-only SQLite staging database into an independently seekable SYD1 file."""
import argparse
import json
import random
from pathlib import Path
import sqlite3
from struct import Struct
import zlib

U32 = Struct(">I")
HEADER = Struct(">4sIIIII")
MAX_BLOCK = 8 << 20
MAX_DIRECTORY = 32 << 20


def number(n):
    """Unsigned base-128 integer, low groups first."""
    encoded = bytearray()
    while n >= 128:
        encoded.append((n & 127) | 128)
        n >>= 7
    encoded.append(n)
    return encoded


def index_blocks(db, target):
    # BINARY collation compares unsigned UTF-8 bytes. Keep a term's postings together.
    keys, ids = bytearray(), bytearray()
    first = previous = b""
    rows = db.execute("SELECT CAST(term AS BLOB),sense FROM lookup ORDER BY term,sense")
    for key, ordinal in rows:
        if len(ids) >= target * 4 and key != previous:
            yield first, encode_index(keys, ids)
            keys, ids = bytearray(), bytearray()
            previous = b""
        if not ids:
            first = key
        shared = 0
        limit = min(len(previous), len(key))
        while shared < limit and key[shared] == previous[shared]:
            shared += 1
        keys.extend(number(shared))
        keys.extend(number(len(key) - shared))
        keys.extend(key[shared:])
        ids.extend(U32.pack(ordinal - 1))
        previous = key
    if ids:
        yield first, encode_index(keys, ids)


def encode_index(keys, ids):
    # Store equal-significance bytes together. High lanes compress well even for random IDs.
    return U32.pack(len(ids) // 4) + b"".join(ids[i::4] for i in range(4)) + keys


def sense_blocks(db, count):
    data = bytearray()
    rows = db.execute("SELECT ordinal,id,label,zh,pinyin,en,ipa,ja,kana FROM senses ORDER BY ordinal")
    for i, (ordinal, *fields) in enumerate(rows, 1):
        if ordinal != i or any("\0" in s for s in fields):
            raise ValueError(f"Invalid sense at ordinal {i}")
        row = "\0".join(fields).encode("utf-8")
        data.extend(number(len(row)))
        data.extend(row)
        if i % count == 0:
            yield data
            data = bytearray()
    if data:
        yield data


def sample_dictionary(db, count):
    # A shared zlib history recovers repetitions across otherwise independent blocks.
    # Sampling by row ID bounds the work and avoids bias toward the start of an alphabet.
    if count < 4096:
        return b""
    seed = bytearray()
    for ordinal in random.Random(73).sample(range(1, count + 1), 1024):
        row = db.execute("SELECT label,zh,pinyin,en,ipa,ja,kana FROM senses WHERE ordinal=?",
                         (ordinal,)).fetchone()
        seed.extend(("\0".join(row) + "\0").encode())
        if len(seed) >= 32768:
            break
    return bytes(seed[-32768:])


def write(db, stream, index_rows, sense_rows, use_preset):
    if min(index_rows, sense_rows) < 1:
        raise ValueError("Block row counts must be positive")
    count = db.execute("SELECT count(*) FROM senses").fetchone()[0]
    if not count:
        raise ValueError("Refusing to build an empty dictionary")
    stream.write(bytes(HEADER.size))
    offsets, anchors = bytearray(), bytearray()

    def block(data, seed=b""):
        if len(data) > MAX_BLOCK:
            raise ValueError("Block too large, reduce the number of rows per block")
        offsets.extend(U32.pack(stream.tell()))
        stream.write(U32.pack(len(data)))
        if seed:
            compressor = zlib.compressobj(9, zdict=seed)
            stream.write(compressor.compress(data) + compressor.flush())
        else:
            stream.write(zlib.compress(data, 9))

    groups = 0
    for key, encoded in index_blocks(db, index_rows):
        anchors.extend(number(len(key)))
        anchors.extend(key)
        block(encoded)
        groups += 1
    if not groups:
        raise ValueError("No lookup terms")
    body = stream.tell()
    seed = sample_dictionary(db, count) if use_preset else b""
    for encoded in sense_blocks(db, sense_rows):
        block(encoded, seed)
    directory = stream.tell()
    offsets.extend(U32.pack(directory))
    metadata = dict(db.execute("SELECT name,value FROM metadata"))
    catalog = offsets + anchors + U32.pack(len(seed)) + seed
    catalog.extend(json.dumps(metadata, sort_keys=True, ensure_ascii=False).encode())
    if len(catalog) > MAX_DIRECTORY:
        raise ValueError("Directory too large")
    stream.write(zlib.compress(catalog, 9))
    size = stream.tell()
    if size >= 1 << 31:
        raise ValueError("SYD1 files must be smaller than 2 GiB")
    stream.seek(0)
    stream.write(HEADER.pack(b"SYD1", groups, count, sense_rows, directory, len(catalog)))
    print(f"{count:,} senses; index {body - HEADER.size:,} B; records {directory - body:,} B; "
          f"directory {size - directory:,} B ({len(catalog):,} B decoded); total {size:,} B")


def pack(database, destination, index_rows=1024, sense_rows=128, use_preset=True):
    temp = destination.with_suffix(".syd.new")
    db = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        with temp.open("wb") as stream:
            write(db, stream, index_rows, sense_rows, use_preset)
        temp.replace(destination)
    finally:
        db.close()
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--index-rows", type=int, default=1024)
    parser.add_argument("--sense-rows", type=int, default=128)
    parser.add_argument("--no-preset", action="store_true")
    args = parser.parse_args()
    pack(args.database, args.destination, args.index_rows, args.sense_rows, not args.no_preset)
