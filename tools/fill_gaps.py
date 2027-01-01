"""Single-pass completion. All proposals are collected before any reaches the database."""
from collections import Counter
import csv
import hashlib

from bridge import FIELDS, JA, EN, ZH, Simplify, ambiguous_synsets, complete, triangle
from build_dictionary import normalize
from institutions import institution
from jitendex import corrections, BAD
from parallel_titles import japanese_names
from supplement import supplement
from web_terms import entities, translation_tables


def editorial(records):
    manual = corrections("jm-zh-v08.tsv")
    out = {}
    for wid, word, en, _ in records:
        if wid in manual:
            check, zh = manual.pop(wid)
            if hashlib.sha256((word + "\0" + en).encode()).hexdigest()[:24] != check:
                raise ValueError("Changed JM sense: " + wid)
            out[wid] = ("zh", zh, "editorial", wid)
    if manual:
        raise ValueError("Recheck newly matched JM senses: " + str(sorted(manual)))
    return out


def source_kind(evidence):
    if evidence.startswith("Q"):
        return "title"
    if evidence.startswith("we:"):
        return "translation_table"
    return "aligned"


def propose(db, records, proposals, titles, tables):
    simplify = Simplify(db)
    names = japanese_names(records, titles, simplify)
    conflicts = set()
    changes = {}
    for wid, field, word, source in complete(db, simplify, tables, titles, conflicts):
        changes[wid] = field, word, source_kind(source), source
    for wid, field, word, source in triangle(db, simplify, conflicts):
        if wid in changes:
            if word in alternatives(field, changes[wid][1]):
                changes[wid] = field, word, changes[wid][2], changes[wid][3]
            else:
                conflicts.add(wid)
                del changes[wid]
        else:
            changes[wid] = field, word, "triangle", source

    # ID-specific evidence is more selective than comparing two short words.
    for wid, ja, en, _ in records:
        if wid in names:
            value, qid = names[wid]
            changes[wid] = "zh", value, "title", qid
        elif wid in proposals:
            value, method = proposals[wid]
            changes[wid] = "zh", value, method, wid
        elif wid.startswith("jm:5") and wid not in changes and wid not in conflicts:
            value = institution(ja, en, simplify)
            if value:
                changes[wid] = "zh", value + "（名称直译）", "literal_name", wid

    for wid in ambiguous_synsets(db, simplify) & changes.keys():
        conflicts.add(wid)
        del changes[wid]
    # WordNet stores the full English and Japanese definitions in the secondary fields.
    for wid, (check, zh) in corrections("wn-zh-v08.tsv").items():
        row = db.execute("SELECT en,ipa,ja,kana FROM senses WHERE id=? AND zh=''", (wid,)).fetchone()
        if not row or hashlib.sha256("\0".join(row).encode()).hexdigest()[:24] != check:
            raise ValueError("Changed WordNet concept: " + wid)
        changes[wid] = "zh", zh, "editorial", wid
    changes.update(editorial(records))
    return changes, conflicts - changes.keys()


def alternatives(field, value):
    return value.split(" / " if field == "en" else "、")


def apply(db, changes, out, supplemental=()):
    fields, methods = Counter(), Counter()
    out.writerow(["id", "field", "translation", "method", "evidence"])
    postings, additions = set(), set()
    for wid, (field, value, method, source) in sorted(changes.items()):
        if field not in FIELDS or not value.strip() or BAD.search(value):
            raise ValueError("Invalid completion: " + wid)
        row = db.execute("SELECT ordinal,zh,en,ja FROM senses WHERE id=?", (wid,)).fetchone()
        if not row or row[1:].count("") != 1 or row[1 + FIELDS.index(field)]:
            raise ValueError("Not an empty bilingual slot: " + wid)
        # Distinguish projected equivalents from words aligned by the original synset ID.
        flag = " · 补译" if wid.startswith("wn:") else ""
        db.execute(f"UPDATE senses SET {field}=?,label=label||? WHERE ordinal=?", (value, flag, row[0]))
        fields[field] += 1
        methods[method] += 1
        out.writerow([wid, field, value, method, source])
        # Never promote uncertain labels into reverse lookup keys.
        if method in {"disputed", "tentative"}:
            continue
        pattern = {"zh": ZH, "ja": JA, "en": EN}[field]
        for term in alternatives(field, value.removesuffix("（名称直译）")):
            if 2 <= len(term) <= 32 and pattern.fullmatch(term):
                target = additions if wid in supplemental else postings
                target.add((normalize(term), row[0]))
    # Preserve earlier reverse keys even if a new supplement could create the same key.
    previous = {term for term, _ in postings}
    postings.update(p for p in additions if p[0] not in previous)
    # Keep existing exact-match lists stable. Add reverse keys only where absent.
    new = {term for term, _ in postings}
    new.difference_update(t for t, in db.execute("SELECT DISTINCT term FROM lookup"))
    db.executemany("INSERT INTO lookup VALUES(?,?)", sorted(p for p in postings if p[0] in new))
    return dict(added=len(changes), fields=dict(fields), methods=dict(methods), new_keys=len(new))


def gaps(db, output=None, conflicts=()):
    missing = Counter(dict.fromkeys(FIELDS, 0))
    for wid, zh, en, ja in db.execute("""SELECT id,zh,en,ja FROM senses
             WHERE (zh='')+(en='')+(ja='')=1 ORDER BY ordinal"""):
        field = FIELDS[(zh, en, ja).index("")]
        missing[field] += 1
        if output:
            reason = "conflict" if wid in conflicts else "insufficient_evidence"
            output.writerow([wid, field, reason, zh, en, ja])
    return missing


def writer(stream):
    return csv.writer(stream, delimiter="\t", lineterminator="\n")


def fill(db, output, folder, proposals):
    pending = output / "jm-pending.tsv"
    with pending.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t")
        header = next(reader)
        records = list(reader)
    before = gaps(db)
    titles = list(entities(folder))
    changes, conflicts = propose(db, records, proposals, titles, translation_tables(folder))
    # Freeze previous alignments first. New translations are never inputs to matching.
    extra = supplement(db, {r[0] for r in records} - changes.keys())
    changes.update(extra)
    conflicts.difference_update(extra)
    with (output / "coverage.tsv").open("w", encoding="utf-8", newline="") as stream:
        stats = apply(db, changes, writer(stream), extra)
    with (output / "gaps.tsv").open("w", encoding="utf-8", newline="") as stream:
        gap_file = writer(stream)
        gap_file.writerow(["id", "field", "reason", "zh", "en", "ja"])
        after = gaps(db, gap_file, conflicts)
    remaining = [r for r in records if r[0] not in changes]
    if before - after != Counter(stats["fields"]):
        raise ValueError("Coverage mismatch")
    with pending.open("w", encoding="utf-8", newline="") as stream:
        table = writer(stream)
        table.writerow(header)
        table.writerows(remaining)
    stats.update(before=dict(before), after=dict(after), conflicts=len(conflicts),
                 jm_before=len(records), jm_supplement=len(extra), jm_after=len(remaining))
    print("coverage", stats, flush=True)
    return stats
