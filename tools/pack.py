"""Stream a read-only SQLite staging database into an independently seekable SYD1 file."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sqlite3
from struct import Struct
import zlib

U32 = Struct(">I")
HEADER = Struct(">4sIIIII")
MAX_BLOCK = 8 << 20
MAX_DIRECTORY = 32 << 20
MAX_PRESET = 32 << 10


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


def frequent(counter, budget):
    # DEFLATE keeps the end of the history longest. Put the most frequent items there.
    parts = []
    for text, count in counter.most_common():
        if count < 2:
            break
        data = text.encode()
        if len(data) < 4:
            continue
        if len(data) > budget:
            break
        parts.append(data)
        budget -= len(data)
    return b"".join(reversed(parts))


def sample_dictionary(db, count):
    if count < 4096:
        return b""
    # Equal strides across sources, at most 16K rows. Bound long glosses as well.
    labels, words, pairs = Counter(), Counter(), Counter()
    step = (count + 16383) // 16384
    for ordinal in range(1, count + 1, step):
        row = db.execute(
            "SELECT label,zh,en,ipa,ja,kana FROM senses WHERE ordinal=?", (ordinal,)).fetchone()
        if row is None:
            raise ValueError(f"Missing sense at ordinal {ordinal}")
        label, zh, en, ipa, ja, kana = row
        labels["\0" + label[:256] + "\0"] += 1
        words.update(w + " " for w in re.findall("[a-zA-Z]{3,25}", en[:256] + " " + ipa[:256]))
        for text in (zh[:256], ja[:256], kana[:256]):
            pairs.update(text[i:i + 2] for i in range(len(text) - 1))
    tail = frequent(words, 12 << 10) + frequent(labels, 2 << 10)
    return frequent(pairs, MAX_PRESET - len(tail)) + tail


def compress_index(data):
    # The high ID bytes, low ID bytes and term suffixes have different symbol
    # distributions. Change Huffman tables within one zlib stream, keeping history.
    rows, = U32.unpack_from(data)
    if rows < 128:
        return zlib.compress(data, 9)
    compressor = zlib.compressobj(9)
    result = bytearray()
    start = 0
    for lane in (2, 3, 4):
        end = 4 + lane * rows
        result.extend(compressor.compress(data[start:end]))
        result.extend(compressor.flush(zlib.Z_BLOCK))
        start = end
    result.extend(compressor.compress(data[start:]))
    result.extend(compressor.flush())
    return result


def inflate_exact(data, size):
    inflater = zlib.decompressobj()
    try:
        decoded = inflater.decompress(data, size + 1)
    except zlib.error as error:
        raise ValueError("Invalid compressed SYD1 data") from error
    if len(decoded) != size or not inflater.eof or inflater.unused_data:
        raise ValueError("Invalid SYD1 stream length")
    return decoded


def read_layout(stream):
    """Read block boundaries (including header and catalog) and preset without loading the pack."""
    size = stream.seek(0, 2)
    stream.seek(0)
    if not HEADER.size < size < 1 << 31:
        raise ValueError("Invalid SYD1 size")
    magic, groups, count, rows, directory, length = HEADER.unpack(stream.read(HEADER.size))
    if (magic != b"SYD1" or min(groups, count, rows) == 0 or
            not HEADER.size < directory < size or size - directory > 34 << 20 or
            not 0 < length <= MAX_DIRECTORY):
        raise ValueError("Invalid SYD1 header")
    blocks = groups + (count + rows - 1) // rows
    pos = (blocks + 1) * 4
    if pos + groups * 2 + 4 > length or HEADER.size + 5 * blocks > directory:
        raise ValueError("Invalid SYD1 block count")
    stream.seek(directory)
    catalog = inflate_exact(stream.read(), length)
    offsets = [n for n, in U32.iter_unpack(catalog[:pos])]
    if offsets[0] != HEADER.size or offsets[-1] != directory or any(
            not 5 <= b - a <= 9 << 20 for a, b in zip(offsets, offsets[1:])):
        raise ValueError("Invalid SYD1 block range")
    for _ in range(groups):
        key_length = 0
        for shift in range(0, 29, 7):
            if pos >= length:
                raise ValueError("Missing SYD1 index anchor")
            byte = catalog[pos]
            pos += 1
            key_length |= (byte & 127) << shift
            if byte < 128:
                break
        else:
            raise ValueError("Invalid SYD1 index anchor")
        pos += key_length
    if pos + 4 > length:
        raise ValueError("Missing SYD1 preset length")
    n, = U32.unpack_from(catalog, pos)
    pos += 4
    if n > MAX_PRESET or pos + n > length:
        raise ValueError("Invalid SYD1 preset length")
    return [0, *offsets, size], catalog[pos:pos + n]


def previous_settings(path):
    with path.open("rb") as source:
        offsets, seed = read_layout(source)
        # Preserve pre-v1.0 index encoding too, so an old pack can still be patched.
        source.seek(offsets[1])
        size, = U32.unpack(source.read(4))
        if not 0 < size <= MAX_BLOCK:
            raise ValueError("Invalid SYD1 index size")
        blob = source.read(offsets[2] - offsets[1] - 4)
        data = inflate_exact(blob, size)
        return seed, blob == zlib.compress(data, 9)


def write(db, stream, index_rows, sense_rows, use_preset, reuse_preset=None):
    if min(index_rows, sense_rows) < 1:
        raise ValueError("Block row counts must be positive")
    count = db.execute("SELECT count(*) FROM senses").fetchone()[0]
    if not count:
        raise ValueError("Refusing to build an empty dictionary")
    if reuse_preset is not None:
        if not use_preset:
            raise ValueError("Cannot reuse a preset with --no-preset")
        seed, legacy_index = previous_settings(reuse_preset)
    else:
        seed = sample_dictionary(db, count) if use_preset else b""
        legacy_index = False
    stream.write(bytes(HEADER.size))
    offsets, anchors = bytearray(), bytearray()

    def block(data, index=False):
        if len(data) > MAX_BLOCK:
            raise ValueError("Block too large, reduce the number of rows per block")
        offsets.extend(U32.pack(stream.tell()))
        stream.write(U32.pack(len(data)))
        if index:
            stream.write(zlib.compress(data, 9) if legacy_index else compress_index(data))
        elif seed:
            compressor = zlib.compressobj(9, zdict=seed)
            stream.write(compressor.compress(data) + compressor.flush())
        else:
            stream.write(zlib.compress(data, 9))

    groups = 0
    for key, encoded in index_blocks(db, index_rows):
        anchors.extend(number(len(key)))
        anchors.extend(key)
        block(encoded, index=True)
        groups += 1
    if not groups:
        raise ValueError("No lookup terms")
    body = stream.tell()
    for encoded in sense_blocks(db, sense_rows):
        block(encoded)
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


def pack(database, destination, index_rows=1024, sense_rows=128, use_preset=True, reuse_preset=None):
    temp = destination.with_suffix(".syd.new")
    db = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        with temp.open("wb") as stream:
            write(db, stream, index_rows, sense_rows, use_preset, reuse_preset)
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
    preset = parser.add_mutually_exclusive_group()
    preset.add_argument("--no-preset", action="store_true")
    preset.add_argument("--reuse-preset", type=Path, metavar="BASE.syd",
                        help="reuse the installed pack's zlib history for a block patch")
    args = parser.parse_args()
    pack(args.database, args.destination, args.index_rows, args.sense_rows,
         not args.no_preset, args.reuse_preset)
