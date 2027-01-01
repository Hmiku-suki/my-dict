"""Replay reviewed additions against the original senses, before exposing any new rows."""
from collections import Counter, defaultdict
import csv
import gzip
import json
import re

from bridge import Simplify
from build_dictionary import ROOT, normalize
from supplement import fingerprint

DATA = ROOT / "data"
LINKS = DATA / "search-links.tsv.gz"
ENTRIES = DATA / "search-entries.tsv"
SOURCES = DATA / "evidence/search-sources.tsv.gz"
RECHECK = DATA / "evidence/recheck.tsv.gz"
LANG = {"zh": "[一-鿿]", "en": "[A-Za-z]", "ja": "[一-鿿ぁ-ヺ々]"}
HEADER = "id fingerprint field value method evidence note"


def records(path=LINKS, header=HEADER):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
        if rows.fieldnames != header.split():
            raise ValueError(f"Bad header in {path}")
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f"Broken row in {path}")
            yield row


def sources(path=SOURCES):
    index = {}
    for row in records(path, "id results"):
        ref = row["id"]
        hits = json.loads(row["results"])
        if (ref in index or not isinstance(hits, list) or not hits or
                not re.fullmatch(r"Q[1-9]\d*|(?:kj|kz|we):\d+:\d+|kt:(?:zh|en|ja|de|es|fr|ru|ko):\d+(?::\d+:\d+)?", ref)):
            raise ValueError(f"Bad external reference {ref}")
        index[ref] = hits
    return index


def validate_refs(db, index, wid, raw):
    refs = raw.split(",")
    if len(refs) != len(set(refs)) or wid in refs:
        raise ValueError("Circular or duplicate reference for " + wid)
    for ref in refs:
        if ref in index:
            continue
        if (not ref or ref.startswith(("Q", "kj:", "kz:", "kt:", "we:")) or
                not db.execute("SELECT 1 FROM senses WHERE id=?", (ref,)).fetchone()):
            raise ValueError(f"Missing evidence {wid} -> {ref}")
    return refs


def alternatives(wid, lang, text):
    if not wid.startswith("cc:"):
        return [text.rstrip("。")]
    if lang == "zh":
        return [text.split("／")[0]]
    # In CC-CEDICT the first and second glosses can include context in parentheses.
    text = re.sub(r"^\([^()]*\)\s*", "", text)
    text = re.sub(r" \([^()]*\)(?= / |; |$)", "", text)
    return [x.removeprefix("to ") for x in re.split(" / |; ", text)[:2]]


def check_translation(index, refs, method, wid, field, value, originals, simplify):
    # A whole page is usable during review. Automatic matches require a single
    # entity or translation group with both originals and the new equivalent.
    if method == "review":
        return
    if method not in ("table", "title") or (method == "title") != refs[0].startswith("Q"):
        raise ValueError(f"Unsupported link method {method}")
    for ref in refs:
        hits = index.get(ref, [])
        if len(hits) != 1:
            raise ValueError("Ambiguous source " + ref)
        if ref.startswith("Q"):
            groups = [[x] for x in hits[0]]
        elif ref.startswith("kt:") and len(ref.split(":")) == 5:
            groups = hits[0][5:8]
        else:
            raise ValueError("Expected a sense-level reference " + ref)
        for lang, original, group in zip(LANG, originals, groups, strict=True):
            words = group if ref.startswith("Q") else [s.strip() for item in group for s in re.split("[/／]", item)]
            if lang == "zh":
                words = list(map(simplify, words))
            if lang == field:
                if value not in words:
                    raise ValueError(f"{value} absent from {ref}")
                continue
            known = alternatives(wid, lang, original)
            if lang == "zh":
                known = list(map(simplify, known))
            if lang == "en":
                # Wikipedia title capitalization does not distinguish common nouns.
                if ref.startswith("Q"):
                    known = [x[:1].lower() + x[1:] for x in known]
                    words = [x[:1].lower() + x[1:] for x in words]
                else:
                    words = [x.removeprefix("to ") for x in words]
            if not set(known).intersection(words):
                raise ValueError(f"{ref} does not match {wid} ({lang})")


def fill(db, index, rows):
    simplify = Simplify(db)
    changes = defaultdict(dict)
    counts = Counter()
    for r in rows:
        wid, field, value, method = (r[k] for k in ("id", "field", "value", "method"))
        if (field not in LANG or field in changes[wid] or not re.search(LANG[field], value)
                or not r["note"].strip() or value.strip() != value or len(value) > 128
                or any(t in value for t in ("存疑", "暂译", "待译", "待核", "�"))):
            raise ValueError("Bad translation for " + wid)
        refs = validate_refs(db, index, wid, r["evidence"])
        changes[wid][field] = (value, r["fingerprint"], method, refs)
        counts[method] += 1

    updates, fields = [], Counter()
    for wid, patch in changes.items():
        row = db.execute("SELECT label,zh,pinyin,en,ipa,ja,kana FROM senses WHERE id=?", (wid,)).fetchone()
        if not row or any(sig != fingerprint(*row) for _, sig, _, _ in patch.values()):
            raise ValueError("Missing or stale original sense " + wid)
        words = dict(zip(LANG, row[1::2]))
        if patch.keys() != {k for k, word in words.items() if not word}:
            raise ValueError("Must fill exactly the missing fields of " + wid)
        fields.update(patch.keys())
        for field, (value, _, method, refs) in patch.items():
            check_translation(index, refs, method, wid, field, value, row[1::2], simplify)
            words[field] = value
        updates.append((*words.values(), wid))
    db.executemany("UPDATE senses SET zh=?,en=?,ja=?,label=label||' · 补译' WHERE id=?", updates)
    return dict(added=len(updates), fields=dict(fields), methods=dict(counts))


def append(db, index, path=ENTRIES):
    postings, seen = [], set()
    counts = Counter()
    for row in records(path, "id kind zh en ja kana keys evidence"):
        wid, kind, zh, en, ja, kana, keys, evidence = row.values()
        validate_refs(db, index, wid, evidence)
        name = kind == "人名音译"
        additional = wid.startswith("name:")
        forms = (en, ja) if name and not additional else (zh, en, ja)
        allowed = {normalize(t.rstrip(" .！!?？。")) for t in forms}
        terms = {normalize(t) for t in keys.split("|")}
        if (not re.fullmatch(r"(?:expr|name):s\d{4}", wid) or additional and not name or kind not in ("人名音译", "日常口语")
                or (zh, en, ja) in seen or not terms <= allowed or any(len(t) < 2 for t in terms)
                or not re.fullmatch("[ぁ-ゖー]+", kana) or name and normalize(ja) != kana
                or not all(re.search(pat, t) for pat, t in zip(LANG.values(), (zh, en, ja)))):
            raise ValueError("Invalid expression " + wid)
        seen.add((zh, en, ja))
        for term in terms:
            total, complete = db.execute("""SELECT count(*), max(zh<>'' AND en<>'' AND ja<>'')
                FROM lookup JOIN senses ON ordinal=sense WHERE term=?""", (term,)).fetchone()
            # Only an explicitly separate name may follow a partial dictionary entry.
            if bool(total) != additional or complete:
                raise ValueError("Unexpected existing result: " + wid)
        ordinal = db.execute("""INSERT INTO senses(id,label,zh,pinyin,en,ipa,ja,kana)
            VALUES(?,?,?,'',?,'',?,?)""", (wid, "专名 · " + kind if additional else kind, zh, en, ja, kana)).lastrowid
        postings.extend((t, ordinal) for t in terms)
        counts[kind] += 1
    new = {t for t, _ in postings if not db.execute("SELECT 1 FROM lookup WHERE term=?", (t,)).fetchone()}
    db.executemany("INSERT INTO lookup VALUES(?,?)", sorted(postings))
    return dict(entries=dict(counts), keys=len(new), postings=len(postings))


def apply(db):
    index = sources()
    return {**fill(db, index, records()), **append(db, index)}
