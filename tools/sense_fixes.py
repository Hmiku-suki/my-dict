"""Reconcile individual v0.9 senses, including stale reverse postings.

The release file records model-assisted reviews, not independent native-speaker
judgments. All data used at build time are local. See docs/sense-fixes.md.
"""
from collections import Counter
import csv
from dataclasses import dataclass
import re

from build_dictionary import ROOT, normalize
from import_lexicons import english_keys
from jitendex import BAD, HAN, forms
from supplement import fingerprint

PATH = ROOT / "data/sense-fixes-v1.tsv"
HEADER = "id fingerprint zh en method evidence reason retire".split()
METHODS = {"contrast", "wikidata", "article", "official", "context",
           "description", "literal", "pending"}


@dataclass(frozen=True)
class Fix:
    fingerprint: str
    zh: str
    en: str
    method: str
    evidence: str
    reason: str
    retire: tuple


def load(path=PATH):
    fixes = {}
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
        if next(reader, None) != HEADER:
            raise ValueError("Unexpected sense fix header")
        for fields in reader:
            wid, sig, zh, en, method, evidence, reason, retire = fields
            refs = evidence.split(",")
            terms = tuple(retire.split(",")) if retire != "-" else ()
            if (wid in fixes or not re.fullmatch(r"jm:[1-9]\d*:[1-9]\d*", wid)
                    or not re.fullmatch(r"[0-9a-f]{24}", sig)
                    or any(not f or f != f.strip() or BAD.search(f) for f in fields)
                    or method not in METHODS or not HAN.search(zh) or len(zh) > 180
                    or (en != "-" and (not re.search("[a-zA-Z]", en) or HAN.search(en)))
                    or ("存疑" in zh) != (method == "pending") or "暂译" in zh
                    or (method == "literal" and "意译" not in zh)
                    or not HAN.search(reason)
                    or any(not re.fullmatch(r"jm:\d+:\d+|Q\d+(?:@\d+)?|CAO|OHCHR|JICA", r)
                           for r in refs)
                    or (method == "wikidata" and not re.fullmatch(r"Q\d+@\d+", refs[0]))
                    or (method == "official" and refs[0] not in {"CAO", "OHCHR", "JICA"})
                    or (method == "contrast" and evidence != wid)
                    or len(terms) != len(set(terms))
                    or any(not t or t != normalize(t) or t in zh for t in terms)):
                raise ValueError("Invalid or duplicate sense correction: " + wid)
            fixes[wid] = Fix(sig, zh, "" if en == "-" else en, method, evidence, reason, terms)
    if not fixes:
        raise ValueError("Missing sense fixes")
    if path == PATH:
        with (ROOT / "data/jm-zh-v09.tsv").open(encoding="utf-8") as source:
            pending = {r["id"] for r in csv.DictReader(source, delimiter="\t")
                       if r["method"] in {"disputed", "tentative"}}
        if pending != {wid for wid, fix in fixes.items() if fix.method != "contrast"}:
            raise ValueError("v0.9 review set changed")
    return fixes


def _english(text):
    return {normalize(t) for t in english_keys(text.split(" / "))}


def _postings(fix, zh, en, ja):
    # One lookup key can be a Chinese alias AND a Japanese word or reading.
    japanese = {normalize(t) for pair in forms(ja) for t in pair}
    old = _english(en)
    aliases = {normalize(z) for z in zh.removesuffix("（名称直译）").split("、")}
    if not set(fix.retire) <= aliases - japanese - old:
        raise ValueError("Can only retire obsolete Chinese equivalents: " + ja)
    remove, add = set(fix.retire), set()
    if fix.en:
        new = _english(fix.en)
        remove |= old - new - japanese
        add |= new - old
    if fix.method not in {"pending", "literal", "description"}:
        # Never turn a title, explanatory fragment or bracketed qualifier into a headword.
        add.update(t for t in fix.zh.split("、") if re.fullmatch("[一-鿿]{2,8}", t))
    return remove, add


def apply(db):
    """Apply once after v0.9, leaving the transaction boundary to the caller."""
    fixes = load()
    changes, removals, additions = [], set(), set()
    counts = Counter()
    zh_changes = en_changes = 0
    for wid, fix in fixes.items():
        row = db.execute("SELECT ordinal,label,zh,pinyin,en,ipa,ja,kana FROM senses WHERE id=?",
                         (wid,)).fetchone()
        if not row or fingerprint(*row[1:]) != fix.fingerprint:
            raise ValueError("Sense changed, review again: " + wid)
        ordinal, _, zh, _, en, _, ja, _ = row
        if fix.zh == zh and (not fix.en or fix.en == en):
            raise ValueError("Redundant sense correction: " + wid)
        remove, add = _postings(fix, zh, en, ja)
        removals.update((t, ordinal) for t in remove)
        additions.update((t, ordinal) for t in add)
        changes.append((fix.zh, fix.en or en, ordinal))
        counts[fix.method] += 1
        zh_changes += fix.zh != zh
        en_changes += (fix.en or en) != en

    # Validate the whole patch first. Never commit other build stages implicitly.
    before = db.total_changes
    db.executemany("DELETE FROM lookup WHERE term=? AND sense=?", sorted(removals))
    removed = db.total_changes - before
    before = db.total_changes
    db.executemany("""INSERT INTO lookup(term,sense) SELECT ?,?
                      WHERE NOT EXISTS (SELECT 1 FROM lookup WHERE term=?)""",
                   ((term, ordinal, term) for term, ordinal in sorted(additions)))
    added = db.total_changes - before
    db.executemany("UPDATE senses SET zh=?,en=? WHERE ordinal=?", changes)
    return dict(reviewed=len(fixes), corrected=len(changes), methods=dict(counts),
                unresolved=counts["pending"],
                zh_corrections=zh_changes, en_corrections=en_changes,
                removed_postings=removed, added_postings=added)
