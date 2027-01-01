"""Load only the frozen JM senses left blank after the earlier alignment rounds."""
import csv
import hashlib
import re

from build_dictionary import ROOT
from jitendex import BAD, HAN

METHODS = {"frequent", "daily", "gloss", "proper", "species", "zh_title",
           "literal_name", "tentative", "disputed"}


def fingerprint(*fields):
    return hashlib.sha256("\0".join(fields).encode()).hexdigest()[:24]


def supplement(db, backlog, path=ROOT / "data/jm-zh-v09.tsv"):
    result = {}
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t")
        if next(reader, None) != ["id", "fingerprint", "zh", "method", "evidence"]:
            raise ValueError("Unexpected supplement header")
        for wid, signature, zh, method, source in reader:
            if wid in result or wid not in backlog or not wid.startswith("jm:"):
                raise ValueError("Duplicate or no longer pending: " + wid)
            row = db.execute("SELECT label,ja,en FROM senses WHERE id=? AND zh=''", (wid,)).fetchone()
            if not row or not all(row) or fingerprint(*row) != signature:
                raise ValueError("JM sense changed, review again: " + wid)
            if (method not in METHODS or BAD.search(zh) or not HAN.search(zh) or zh != zh.strip()
                    or len(zh) > 180 or ("暂译" in zh) != (method == "tentative")
                    or ("存疑" in zh) != (method == "disputed")
                    or not (re.fullmatch(r"Q[1-9]\d*", source) if method == "zh_title" else source == wid)):
                raise ValueError("Invalid Chinese supplement: " + wid)
            result[wid] = "zh", zh, method, source
    if result.keys() != backlog:
        raise ValueError(f"Missing translations for {len(backlog - result.keys())} JM senses")
    return result
