"""Create a SYD1 block patch. Sign the resulting payload with SignDelta.java."""
import argparse
import hashlib
from io import BytesIO
from pathlib import Path
from struct import Struct

from pack import U32, read_layout

SIGNED = Struct(">4s32s32sI")
LIMIT = 160 << 20


def layout(data):
    if not 0 < len(data) <= LIMIT:
        raise ValueError("Not a supported pack")
    return read_layout(BytesIO(data))


def blocks(data):
    offsets, _ = layout(data)
    return zip(offsets, offsets[1:])


def make_patch(base, target):
    """Negative lengths copy a span of the installed APK. Positive lengths carry bytes."""
    spans = {base[i:j]: i for i, j in blocks(base)}
    encoded = bytearray(SIGNED.pack(b"SYD+", hashlib.sha256(base).digest(),
                                   hashlib.sha256(target).digest(), len(target)))
    ops = []
    for i, j in blocks(target):
        pos = spans.get(target[i:j])
        if ops and ((pos is None and ops[-1][0] is None) or
                    (pos is not None and ops[-1][0] is not None and
                     ops[-1][0] + ops[-1][2] - ops[-1][1] == pos)):
            ops[-1][2] = j
        else:
            ops.append([pos, i, j])
    if len(ops) > 100000:
        raise ValueError("Too many patch instructions")
    for pos, i, j in ops:
        if pos is None:
            encoded += U32.pack(j - i) + target[i:j]
        else:
            encoded += Struct(">iI").pack(i - j, pos)
    return encoded


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "target", "payload"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    payload = make_patch(args.base.read_bytes(), args.target.read_bytes())
    args.payload.write_bytes(payload)
    print(f"Unsigned patch: {len(payload)} bytes. Sign with the Android release key.")
