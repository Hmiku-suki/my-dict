"""Fill blank columns in the original ordered inventory. Never add a lookup or a sense."""
import argparse
import csv
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from bridge import Simplify
from build_dictionary import normalize
from search_links import DATA, records
from supplement import fingerprint
from whole_coverage import FIELDS, SCRIPT, validate_totals as validate_previous

SIZE = 913879
BEFORE = 562660
EXISTING_NAMES = 842918
EXISTING_EXPRESSIONS = 16
IDS = "0958c47cb886ecb269d059f1d5b740989147b71be60a5138b2bea3337fce7430"
ORIGINAL = "10179ba16c0565851721d9e8cf48f61de1b26177557377cb23949680a6db77a1"
HEADER = "id fingerprint zh en ja method"
LINKS = DATA / "core-completions.tsv.gz"
SOURCES = DATA / "evidence/core-sources.tsv.gz"
METHODS = {"expression", "idiom", "parallel", "cross", "tail"}


def completions():
    return records(LINKS, HEADER)


def inventory(db, baseline=False):
    ids, content = sha256(), sha256()
    count = complete = 0
    missing = Counter()
    for n, wid, zh, en, ja in db.execute(
            "SELECT ordinal,id,zh,en,ja FROM senses WHERE ordinal<=? ORDER BY ordinal", (SIZE,)):
        count += 1
        ids.update(f"{n}\t{wid}\n".encode())
        if baseline:
            content.update(("\0".join((wid, zh, en, ja)) + "\n").encode())
        if zh.strip() and en.strip() and ja.strip():
            complete += 1
        else:
            missing["+".join(k for k, v in zip(FIELDS, (zh, en, ja)) if not v.strip())] += 1
    if count != SIZE or ids.hexdigest() != IDS:
        raise ValueError("Changed original sense inventory")
    if baseline and (content.hexdigest() != ORIGINAL or complete != BEFORE):
        raise ValueError("Unexpected pre-completion translations")
    return dict(records=count, ids=IDS, complete=complete, remaining=count - complete,
                missing=dict(sorted(missing.items())))


def check_values(row, old):
    wid = row["id"]
    values = tuple(row[k] for k in FIELDS)
    if (row["method"] not in METHODS or fingerprint(*old) != row["fingerprint"]
            or not any(values) or any(bool(v) == bool(prev) for v, prev in zip(values, old[1::2]))):
        raise ValueError("Stale, partial or overwriting completion " + wid)
    for pattern, text in zip(SCRIPT, values):
        if text and (len(text) > 128 or text.strip() != text or not pattern.search(text)
                     or re.search(r"[\x00-\x1f�]|待核|暂译|存疑|待译|未收录|未翻译|^unknown translation$", text)):
            raise ValueError("Invalid translation " + wid)
    return values


def check_source(db, simplify, row, old, proof):
    """Check the saved excerpts against the actual fields, without trusting a match score."""
    wid, method = row["id"], row["method"]
    words = old[1::2]
    fields = [n for n, field in enumerate(FIELDS) if row[field]]
    hits = set()
    source_type = wid.partition(":")[0]
    headword = words[{"wzj": 2, "wjj": 2, "wje": 1, "wze": 1}.get(source_type, 0)]
    head = normalize(simplify(headword))
    for ref in proof.get("senses", []):
        source = db.execute("SELECT zh,en,ja FROM senses WHERE id=? AND ordinal<=?", (ref, SIZE)).fetchone()
        if (not source or ref == wid or not head
                or not any(normalize(headword) in normalize(v) or head in normalize(simplify(v)) for v in source)):
            raise ValueError("Missing or circular source for " + wid)
        for n in fields:
            if row[FIELDS[n]] in (simplify(source[n]) if n == 0 else source[n]):
                hits.add(n)
    for ref, head, lang, digest, gloss in proof.get("wiki", []):
        if (not re.fullmatch(r"(zh|ja|en)@[1-9]\d*", ref) or lang not in FIELDS
                or not re.fullmatch("[a-f0-9]{64}", digest) or not head or not gloss
                or head not in headword.split("／")):
            raise ValueError("Invalid revision for " + wid)
        n = FIELDS.index(ref[:2])
        if n in fields and row[FIELDS[n]] in (simplify(gloss) if n == 0 else gloss):
            hits.add(n)
    if method == "parallel" and not proof.get("wiki"):
        raise ValueError("No external revision for " + wid)
    if method in ("idiom", "parallel") and hits != set(fields):
        raise ValueError("Translation missing from source excerpts for " + wid)
    if method == "tail":
        tail = old[2].partition("——")[2].strip()
        if (not wid.startswith("wzz:") or not tail or proof.get("tail") != tail
                or not any(ref.startswith("zh@") and head == words[0] and lang == "zh"
                           and gloss.partition("——")[2].strip() == tail
                           for ref, head, lang, digest, gloss in proof.get("wiki", []))):
            raise ValueError("Incomplete riddle ending for " + wid)
    original_gloss = {"wjj": 6, "wzz": 2, "cc": 3, "wjz": 5, "wje": 5, "wzj": 1, "wze": 1}
    column = original_gloss.get(wid.partition(":")[0])
    if method == "expression" and (not column or not old[column] or proof.get("gloss") != old[column]):
        raise ValueError("Missing original expression for " + wid)
    if method == "cross":
        paths = proof.get("paths", [])
        if (len(fields) != 1 or len(paths) != 2 or len({path[0] for path in paths}) != 2
                or {path[1] for path in paths} != set(range(3)) - set(fields)):
            raise ValueError("Two independent language paths required for " + wid)
        for ref, n, term, result in paths:
            if (not re.fullmatch(r"(?:kt|kj|kz|jm|wn|wje|wze|wzj|wjz|cc|expr|ej|ec):[A-Za-z0-9:-]+", ref)
                    or ref == wid or not term
                    or term not in simplify(words[n]).lower() or result != row[FIELDS[fields[0]]]):
                raise ValueError("Evidence does not match " + wid)


def fill(db, changes, evidence, simplify):
    methods, fields = Counter(), Counter()
    # Validate against the unchanged input, so that two new rows cannot support each other.
    updates = {}
    for row in changes:
        wid = row["id"]
        old = db.execute("""SELECT label,zh,pinyin,en,ipa,ja,kana FROM senses
                            WHERE id=? AND ordinal<=?""", (wid, SIZE)).fetchone()
        if not old or wid in updates or wid not in evidence:
            raise ValueError("Unknown, duplicate or unsupported sense " + wid)
        values = check_values(row, old)
        check_source(db, simplify, row, old, evidence[wid])
        methods[row["method"]] += 1
        fields.update(field for field, val in zip(FIELDS, values) if val)
        updates[wid] = tuple(prev or val for prev, val in zip(old[1::2], values)) + (wid,)
    if updates.keys() != evidence.keys():
        raise ValueError("Orphan evidence")
    db.executemany("""UPDATE senses SET zh=?,en=?,ja=?,label=label || ' · 参考补译'
                      WHERE id=?""", updates.values())
    return dict(added=len(updates), fields=dict(fields), methods=dict(methods))


def apply(db):
    before = inventory(db, baseline=True)
    evidence = {}
    for row in records(SOURCES, "id evidence"):
        if row["id"] in evidence:
            raise ValueError("Duplicate evidence")
        evidence[row["id"]] = json.loads(row["evidence"])
    changes = fill(db, completions(), evidence, Simplify(db))
    after = inventory(db)
    if after["complete"] != before["complete"] + changes["added"]:
        raise ValueError("Unexpected number of completed senses")
    return dict(**after, before=before["complete"], **changes)


def validate_totals(total, complete, v1):
    core = v1.get("fixed", {})
    whole = v1.get("whole", {})
    added = core.get("added", 0)
    validate_previous(total, complete - added, whole)
    if (whole["names"]["added"] != EXISTING_NAMES or whole.get("expressions") != EXISTING_EXPRESSIONS
            or core.get("records") != SIZE or core.get("ids") != IDS or core.get("before") != BEFORE
            or whole["original"]["records"] != SIZE or whole["original"]["complete"] + whole["added"] != BEFORE
            or core.get("complete") != BEFORE + added or not 0 < added <= SIZE - BEFORE
            or core.get("remaining") != SIZE - BEFORE - added
            or sum(core.get("missing", {}).values()) != core["remaining"]
            or sum(core.get("methods", {}).values()) != added
            or not added <= sum(core.get("fields", {}).values()) <= 2 * added):
        raise ValueError("Inconsistent original dictionary totals")


def export_queries(db, path):
    """Generate paired before/after queries from the original headword, not its translation."""
    seen = set()
    with path.open("x", encoding="utf-8") as stream:
        for change in completions():
            wid = change["id"]
            zh, en, ja = db.execute("SELECT zh,en,ja FROM senses WHERE id=? AND ordinal<=?",
                                    (wid, SIZE)).fetchone()
            if wid.startswith(("wjj:", "wzj:")):
                key = ("ja", ja)
            elif wid.startswith(("wje:", "wze:")):
                key = ("en", en)
            else:
                key = ("zh", zh.split("／")[0])
            if not key[1] or re.search(r"[\r\n\t]", key[1]):
                raise ValueError("No unambiguous headword for " + wid)
            if key not in seen:
                print(*key, sep="\t", file=stream)
                seen.add(key)
    return len(seen)


def priority(wid, label, english):
    if re.search(r"口语|俚语|\((?:coll\.|slang|informal)", label + english):
        return 0
    if wid.startswith(("wjj:", "wzz:")) or re.search(
            r"成语|熟语|惯用语|谚语|俗语|idiom|proverb", label + english):
        return 1
    if "短语" in label or (wid.startswith(("wje:", "wze:")) and " " in english):
        return 2
    return 3


def export_queue(db, path):
    """Every original gap, including two blank columns, in review order."""
    groups = Counter()
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow("priority id fingerprint missing label zh pinyin en ipa ja kana".split())
        db.create_function("priority", 3, priority)
        for rank, wid, *old in db.execute("""
            SELECT priority(id,label,en),id,label,zh,pinyin,en,ipa,ja,kana
              FROM senses WHERE ordinal<=? AND (trim(zh)='' OR trim(en)='' OR trim(ja)='')
              ORDER BY 1, ordinal""", (SIZE,)):
            missing = "+".join(k for k, v in zip(FIELDS, old[1::2]) if not v.strip())
            writer.writerow((rank, wid, fingerprint(*old), missing, *old))
            groups[rank] += 1
    return dict(groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("build/lexicon/trilingual.db"))
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--queue", type=Path, help="New TSV for the next review batch")
    parser.add_argument("--queries", type=Path, help="New headword TSV for SearchCoverage")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as database:
        result = inventory(database)
        if args.queries:
            result["queries"] = export_queries(database, args.queries)
        if args.queue:
            result["queue"] = export_queue(database, args.queue)
            if sum(result["queue"].values()) != result["remaining"]:
                raise ValueError("Review queue missing original senses")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.require_complete and result["remaining"]:
        raise SystemExit("Original dictionary still has incomplete senses")
