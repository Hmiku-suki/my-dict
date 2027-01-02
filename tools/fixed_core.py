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
from import_lexicons import english_keys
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
CONFLICTS = DATA / "evidence/core-conflicts.tsv"
CORRECTIONS = DATA / "evidence/core-corrections.tsv"
CORRECTION_HEADER = "id fingerprint field before after references reason"
# Only glosses. Never edit headwords, readings, lookup keys, IDs or ordinals.
GLOSSES = {"cc": ("en", 3, 1), "wn": ("kana", 6, 2), "wjz": ("ja", 5, 2),
           "wzz": ("pinyin", 2, 0), "wjj": ("kana", 6, 2),
           "wze": ("zh", 1, 0), "wje": ("ja", 5, 2), "wzj": ("zh", 1, 0)}
SOURCE_GLOSS = {"wjj": 6, "wzz": 2, "cc": 3, "wjz": 5, "wje": 5, "wzj": 1,
                "wze": 1, "wn": 4, "cow": 2, "wnja": 6}
METHODS = {"expression", "idiom", "parallel", "cross", "tail", "ioc"}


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


def check_bird(row, words, evidence):
    """Match an existing species by its binomial and at least one common name."""
    match = re.fullmatch(r"\(bird species of China\) (.+?) \(([A-Z][a-z]+ [a-z]+)\)", words[1])
    if not match or not row["id"].startswith("cc:") or len(evidence) != 6:
        raise ValueError("Expected CC-CEDICT species and IOC source row")
    number, taxon, english, zh, traditional, ja = evidence

    def letters(name):
        return re.sub("[^a-z]", "", name.lower())

    names_match = (bool(letters(english)) and letters(match[1]) == letters(english)
                   or set(words[0].split("／")).intersection([zh, traditional]))
    if (not isinstance(number, int) or number < 2 or taxon != match[2] or not names_match
            or ja != row["ja"] or not re.fullmatch("[ァ-ヺー・]+", ja)):
        raise ValueError("IOC species mismatch for " + row["id"])


def check_taxonomy(row, english, proof):
    """Require an exact scientific name, its rank and the cited NCBI identifier."""
    taxon = proof.get("taxonomy")
    if not isinstance(taxon, list) or len(taxon) != 4:
        raise ValueError("Missing taxon for " + row["id"])
    name, rank, group, taxid = taxon
    ranks = {"class", "subclass", "phylum", "order", "suborder",
             "family", "subfamily", "genus", "subgenus", "species"}
    marker = name if rank == "species" else f"{rank} {name}"
    if (not row["id"].startswith("wn:") or rank not in ranks
            or not re.fullmatch("[A-Z][a-z]+ [a-z]+" if rank == "species" else "[A-Z][a-z]+", name)
            or marker not in english.split(", ") or not group
            or not isinstance(taxid, int) or taxid <= 0
            or f"https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id={taxid}"
            not in proof.get("references", [])):
        raise ValueError("Inconsistent taxon for " + row["id"])


def check_source(db, simplify, row, old, proof):
    """Check the saved excerpts against the actual fields, without trusting a match score."""
    wid, method = row["id"], row["method"]
    words = old[1::2]
    fields = [n for n, field in enumerate(FIELDS) if row[field]]
    hits = set()
    source_type = wid.partition(":")[0]
    headword = words[{"wzj": 2, "wjj": 2, "wnja": 2, "wje": 1, "wze": 1, "wn": 1}.get(source_type, 0)]
    head = normalize(simplify(headword))
    for ref in proof.get("senses", []):
        source = db.execute("SELECT zh,en,ja FROM senses WHERE id=? AND ordinal<=?", (ref, SIZE)).fetchone()
        if (not source or ref == wid or not head
                or not any(normalize(headword) in normalize(v) or head in normalize(simplify(v)) for v in source)):
            raise ValueError("Missing or circular source for " + wid)
        for n in fields:
            if row[FIELDS[n]] in (simplify(source[n]) if n == 0 else source[n]):
                hits.add(n)
    # A page consulted for context can cover many meanings. It cannot supply a hit.
    if "context" in proof:
        ref, title, lang, digest = proof["context"]
        if (method != "expression" or proof.get("wiki") or title not in headword.split("／")
                or not title or not re.fullmatch(r"(zh|ja|en)@[1-9]\d*", ref)
                or lang not in FIELDS or not re.fullmatch("[a-f0-9]{64}", digest)):
            raise ValueError("Invalid reference page for " + wid)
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
    if method == "ioc":
        check_bird(row, words, proof.get("ioc15.2", []))
    if method == "tail":
        tail = old[2].partition("——")[2].strip()
        if (not wid.startswith("wzz:") or not tail or proof.get("tail") != tail
                or not any(ref.startswith("zh@") and head == words[0] and lang == "zh"
                           and gloss.partition("——")[2].strip() == tail
                           for ref, head, lang, digest, gloss in proof.get("wiki", []))):
            raise ValueError("Incomplete riddle ending for " + wid)
    column = SOURCE_GLOSS.get(source_type)
    if "subject" in proof:
        if (method != "expression" or priority(wid, old[0], words[1]) != 3
                or not proof["subject"] or any(
                    not re.fullmatch(r"https://[a-zA-Z0-9.-]+/\S+", ref)
                    for ref in proof.get("references", []))):
            raise ValueError("Invalid P3 evidence for " + wid)
        if proof["subject"] == "taxa":
            check_taxonomy(row, words[1], proof)
    if "peer" in proof:
        # Local synset IDs can collide outside PWN. A peer is only a citation of a
        # selected original lemma, never a licence to join the two synsets.
        other = {"cow": "wnja", "wnja": "cow"}.get(source_type)
        peer = proof["peer"]
        if not other or method != "expression" or peer != other + ":" + wid.partition(":")[2]:
            raise ValueError("Invalid local WordNet peer for " + wid)
        original = db.execute("SELECT zh,ja FROM senses WHERE id=? AND ordinal<=?",
                              (peer, SIZE)).fetchone()
        index = int(other == "wnja")
        if not original or row[("zh", "ja")[index]] not in original[index].split("、"):
            raise ValueError("Missing original WordNet lemma for " + wid)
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


def check_correction(row, old, note):
    wid = row["id"]
    field, index, script = GLOSSES.get(wid.partition(":")[0], ("", 0, 0))
    value = note["after"]
    refs = note["references"].split()
    if field == "en" and (list(english_keys(old[index].split(" / "))) !=
                          list(english_keys(value.split(" / ")))):
        raise ValueError("Gloss correction would change lookup keys for " + wid)
    if (not field or note["field"] != field or row["method"] != "expression"
            or note["id"] != wid or note["fingerprint"] != row["fingerprint"]
            or note["before"] != old[index] or not old[index] or value == old[index]
            or not SCRIPT[script].search(value) or value != value.strip() or len(value) > 128
            or re.search(r"[\x00-\x1f�]|待核|待译|存疑", value)
            or not note["reason"].strip() or not refs
            or any(not re.fullmatch(r"https://[a-zA-Z0-9.-]+/\S+", ref) for ref in refs)
            or (field == "pinyin" and not value.startswith(old[1] + " —— "))):
        raise ValueError("Invalid gloss correction " + wid)
    return field, value


def fill(db, changes, evidence, simplify, corrections=()):
    methods, fields = Counter(), Counter()
    # Validate against the unchanged input, so that two new rows cannot support each other.
    updates = {}
    notes = {}
    for note in corrections:
        if note["id"] in notes:
            raise ValueError("Duplicate gloss correction")
        notes[note["id"]] = note
    for row in changes:
        wid = row["id"]
        old = db.execute("""SELECT label,zh,pinyin,en,ipa,ja,kana FROM senses
                            WHERE id=? AND ordinal<=?""", (wid, SIZE)).fetchone()
        if not old or wid in updates or wid not in evidence:
            raise ValueError("Unknown, duplicate or unsupported sense " + wid)
        values = check_values(row, old)
        check_source(db, simplify, row, old, evidence[wid])
        if wid in notes:
            check_correction(row, old, notes[wid])
            if wid.startswith(("wzj:", "wjz:")):
                # wiki_lexicon.reverse_key may also index an entire verified gloss.
                before, after = (normalize(notes[wid][k].removesuffix("。").removesuffix("."))
                                 for k in ("before", "after"))
                if before != after and db.execute(
                        "SELECT 1 FROM lookup WHERE term=? AND sense=(SELECT ordinal FROM senses WHERE id=?)",
                        (before, wid)).fetchone():
                    raise ValueError("Gloss correction would orphan a reverse lookup for " + wid)
            if notes[wid]["references"].split() != evidence[wid].get("references"):
                raise ValueError("Mismatched correction references " + wid)
        methods[row["method"]] += 1
        fields.update(field for field, val in zip(FIELDS, values) if val)
        updates[wid] = tuple(prev or val for prev, val in zip(old[1::2], values)) + (wid,)
    if updates.keys() != evidence.keys():
        raise ValueError("Orphan evidence")
    if not notes.keys() <= updates.keys():
        raise ValueError("Correction without a matching completion")
    db.executemany("""UPDATE senses SET zh=?,en=?,ja=?,label=label || ' · 参考补译'
                      WHERE id=?""", updates.values())
    # Field names are constants. All rows were checked against the unmodified snapshot.
    for field in sorted({name for name, _, _ in GLOSSES.values()}):
        db.executemany(f"UPDATE senses SET {field}=? WHERE id=?",
                       ((v["after"], k) for k, v in notes.items() if v["field"] == field))
    return dict(added=len(updates), corrected=len(notes), fields=dict(fields), methods=dict(methods))


def verify_conflicts(db, conflicts, incoming=()):
    """Keep known disagreements out of coverage until reviewed and removed from the list."""
    seen = set()
    for item in conflicts:
        wid = item["id"]
        old = db.execute("""SELECT label,zh,pinyin,en,ipa,ja,kana FROM senses
                            WHERE id=? AND ordinal<=?""", (wid, SIZE)).fetchone()
        refs = item["revisions"].split()
        if (not old or wid in incoming or wid in seen or all(old[1::2]) or fingerprint(*old) != item["fingerprint"]
                or not refs or not item["reason"].strip()
                or any(not re.fullmatch(r"(zh|ja|en)@[1-9]\d*", ref) for ref in refs)):
            raise ValueError("Stale, completed or invalid conflict " + wid)
        seen.add(wid)
    return len(seen)


def apply(db):
    before = inventory(db, baseline=True)
    evidence = {}
    for row in records(SOURCES, "id evidence"):
        if row["id"] in evidence:
            raise ValueError("Duplicate evidence")
        evidence[row["id"]] = json.loads(row["evidence"])
    verify_conflicts(db, records(CONFLICTS, "id fingerprint revisions reason"), evidence)
    changes = fill(db, completions(), evidence, Simplify(db), records(CORRECTIONS, CORRECTION_HEADER))
    after = inventory(db)
    if after["complete"] != before["complete"] + changes["added"]:
        raise ValueError("Unexpected number of completed senses")
    groups = by_priority(db)
    if sum(groups.values()) != after["remaining"]:
        raise ValueError("Priority groups differ from the fixed inventory")
    return dict(**after, before=before["complete"], by_priority=groups, **changes)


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
            or set(core.get("by_priority", {})) != {"0", "1", "2", "3"}
            or sum(core["by_priority"].values()) != core["remaining"]
            or any(n < 0 for n in core["by_priority"].values())
            or sum(core.get("methods", {}).values()) != added
            or not added <= sum(core.get("fields", {}).values()) <= 2 * added):
        raise ValueError("Inconsistent original dictionary totals")


def query_targets(db, previous=None):
    """Keep every target ID, including multiple senses that share one lookup."""
    targets = {}
    already = {row["id"] for row in records(previous, HEADER)} if previous else set()
    for change in completions():
        wid = change["id"]
        if wid in already:
            continue
        zh, en, ja = db.execute("SELECT zh,en,ja FROM senses WHERE id=? AND ordinal<=?",
                                (wid, SIZE)).fetchone()
        if wid.startswith("wnja:"):
            key = ("ja", ja.partition("、")[0])
        elif wid.startswith("cow:"):
            key = ("zh", zh.partition("、")[0])
        elif wid.startswith(("wjj:", "wzj:")):
            key = ("ja", ja)
        elif wid.startswith("wn:"):
            # WordNet displays multiple synonyms but indexes each lemma separately.
            key = ("en", en.partition(", ")[0])
        elif wid.startswith(("wje:", "wze:")):
            key = ("en", en)
        else:
            key = ("zh", zh.split("／")[0])
        if not key[1] or re.search(r"[\r\n\t]", key[1]):
            raise ValueError("No unambiguous headword for " + wid)
        targets.setdefault(key, set()).add(wid)
    return targets


def export_queries(db, path, previous=None):
    """Generate paired before/after queries from the original headword."""
    targets = query_targets(db, previous)
    with path.open("x", encoding="utf-8") as stream:
        for key in targets:
            print(*key, sep="\t", file=stream)
    return len(targets)


def search_hits(targets, report):
    """Count actual target IDs in the preview separately from any complete card."""
    remaining = targets.copy()
    hits = Counter()
    for row in report:
        key = row["set"], row["query"]
        wanted = remaining.pop(key, None)
        if not wanted:
            raise ValueError("Duplicate or unexpected search query")
        visible = wanted.intersection(row["ids"].split(","))
        hits["queries"] += 1
        hits["complete"] += row["complete"] == "true"
        hits["target_queries"] += bool(visible)
        hits["target_senses"] += len(visible)
        hits["senses"] += len(wanted)
    if remaining:
        raise ValueError("Incomplete search report")
    return dict(hits)


def priority(wid, label, english):
    if re.search(r"口语|俚语|\((?:coll\.|slang|informal)", label + english):
        return 0
    if wid.startswith(("wjj:", "wzz:")) or re.search(
            r"成语|熟语|惯用语|谚语|俗语|idiom|proverb", label + english):
        return 1
    if "短语" in label or (wid.startswith(("wje:", "wze:")) and " " in english):
        return 2
    return 3


def by_priority(db):
    """Report the same disjoint priority groups used to order the review queue."""
    groups = {str(i): 0 for i in range(4)}
    db.create_function("priority", 3, priority)
    for rank, count in db.execute("""
        SELECT priority(id,label,en),count(*) FROM senses
        WHERE ordinal<=? AND (trim(zh)='' OR trim(en)='' OR trim(ja)='')
        GROUP BY 1""", (SIZE,)):
        groups[str(rank)] = count
    return groups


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
    parser.add_argument("--report", type=Path, help="Check SearchCoverage results against the target IDs")
    parser.add_argument("--since", type=Path, help="Prior completion TSV or TSV.gz to exclude from the batch")
    args = parser.parse_args()
    if args.since and not (args.queries or args.report):
        parser.error("--since requires --queries or --report")
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as database:
        result = inventory(database)
        result["by_priority"] = by_priority(database)
        if args.queries:
            result["queries"] = export_queries(database, args.queries, args.since)
        if args.report:
            report = records(args.report, "set query match ids complete missing")
            result["search"] = search_hits(query_targets(database, args.since), report)
        if args.queue:
            result["queue"] = export_queue(database, args.queue)
            if sum(result["queue"].values()) != result["remaining"]:
                raise ValueError("Review queue missing original senses")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.require_complete and result["remaining"]:
        raise SystemExit("Original dictionary still has incomplete senses")
