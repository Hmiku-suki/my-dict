"""Match the English and Chinese Jitendex archives to individual current JMdict senses."""
from build_dictionary import ROOT, normalize
import hashlib
import csv
from collections import Counter, defaultdict
from itertools import zip_longest
import json
import re
from zipfile import ZipFile

HAN = re.compile(r"[\u3400-\u9fff]")
WORD = re.compile(r"[\u3400-\u9fff]{2,10}")
BAD = re.compile(r"[\x00-\x1f<>\[\]{}]|https?://|待核|未翻译|暂无释义|^参见|^同上")
BANK = re.compile(r"term_bank_([0-9]+)\.json")


def elements(value):
    return value if isinstance(value, list) else [value]


def nodes(value, kind):
    """Never follow a cross-reference or pick up a translation from an example."""
    for part in elements(value):
        if not isinstance(part, dict):
            continue
        tag = part.get("data", {}).get("content")
        if tag == kind:
            yield part
        elif tag not in ("xref", "antonym", "example", "attribution", "redirect", "forms"):
            yield from nodes(part.get("content"), kind)


def plain(value):
    if isinstance(value, str):
        return value.strip()
    return ""  # A partial rich-text gloss could change the meaning.


def glosses(sense):
    for group in nodes(sense.get("content"), "glossary"):
        items = elements(group.get("content"))
        return tuple(plain(item.get("content")) if isinstance(item, dict) else "" for item in items)
    return tuple(plain(item.get("content")) for item in nodes(sense, "info-gloss-content"))


def paired(en, zh):
    """Match records and sense positions ONLY within two editions of the same snapshot."""
    if (en[:5], en[6:]) != (zh[:5], zh[6:]):
        raise ValueError("Jitendex source/translation row mismatch")
    left, right = (list(nodes(row[5], "sense")) for row in (en, zh))
    if len(left) != len(right):
        return
    for original, translated in zip(left, right):
        if original.get("style") != translated.get("style"):
            return
    for original, translated in zip(left, right):
        a, b = glosses(original), glosses(translated)
        if not a or not b or not all(a) or not all(b):
            continue
        meaning = "、".join(dict.fromkeys(b))
        if HAN.search(meaning) and not BAD.search(meaning) and len(meaning) <= 180:
            yield " / ".join(a), tuple(dict.fromkeys(b))


def candidates(folder, *, include_review=False):
    """Key on sequence, spelling, reading and the ENTIRE English gloss group."""
    with (folder / "jitendex-review.csv").open(encoding="utf-8-sig", newline="") as stream:
        excluded = {int(row["jmdict_id"]) for row in csv.DictReader(stream)}
    meanings = defaultdict(set)
    with ZipFile(folder / "jitendex-en.zip") as source, ZipFile(folder / "jitendex-zh.zip") as target:
        def banks(archive):
            return {n for n in archive.namelist() if BANK.fullmatch(n)}
        names = banks(source)
        if not names or names != banks(target):
            raise ValueError("Jitendex archives have different term banks")
        for name in sorted(names):
            for en, zh in zip_longest(json.loads(source.read(name)), json.loads(target.read(name))):
                if en is None or zh is None:
                    raise ValueError("Different term counts in " + name)
                sequence = en[6]
                if sequence <= 0 or (sequence in excluded and not include_review):
                    continue
                for group, meaning in paired(en, zh):
                    meanings[(sequence, en[0], en[1] or en[0], group)].add(meaning)
    return meanings, excluded


def forms(word):
    """Enumerate only the written/reading pairs allowed by jm_senses()."""
    for chunk in word.split("；"):
        if "【" in chunk and chunk.endswith("】"):
            written, kana = chunk[:-1].split("【", 1)
            for form in written.split("、"):
                for reading in kana.split("、"):
                    yield form, reading
        else:
            for reading in chunk.split("、"):
                yield reading, reading


def resolve(lookup, seq, word, english):
    matches = set()
    for form, reading in forms(word):
        matches.update(lookup.get((seq, form, reading, english), ()))
    # Different spellings may receive different paraphrases. Retain only whole
    # glosses shared by every matched variant. Never split a sentence at "、".
    if not matches:
        return ""
    first = min(matches)
    return "、".join(t for t in first if all(t in choice for choice in matches))


def corrections(name="jm-zh.tsv"):
    with (ROOT / "data" / name).open(encoding="utf-8") as stream:
        result = {}
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["id"] in result or not HAN.search(row["zh"]) or BAD.search(row["zh"]):
                raise ValueError("Invalid JM translation: " + row["id"])
            result[row["id"]] = row["fingerprint"], row["zh"]
        return result


def enrich(folder, db, proposals):
    from reconcile import disputes, rerank
    lookup, excluded = candidates(folder, include_review=True)
    stats = Counter(excluded_ids=len(excluded))
    edits = corrections()
    records = db.execute("SELECT ordinal,id,ja,en FROM senses ORDER BY ordinal").fetchall()
    pending = []
    for ordinal, wid, word, english in records:
        seq = int(wid.split(":")[1])
        if wid in edits:
            fingerprint, translation = edits.pop(wid)
            if hashlib.sha256((word + "\0" + english).encode()).hexdigest()[:24] != fingerprint:
                raise ValueError("Recheck changed JM sense: " + wid)
            stats["editorial"] += 1
        else:
            translation = "" if seq in excluded else resolve(lookup, seq, word, english)
        if not translation:
            reason = "upstream_review" if seq in excluded else "no_unique_match"
            stats[reason] += 1
            pending.append((wid, word, english, reason))
            continue
        db.execute("UPDATE senses SET zh=? WHERE ordinal=?", (translation, ordinal))
        # Only index whole, short Chinese equivalents, never substrings in explanations.
        terms = {normalize(w) for w in translation.split("、") if WORD.fullmatch(w)}
        start = db.total_changes
        db.executemany("INSERT OR IGNORE INTO lookup VALUES(?,?)", [(t, ordinal) for t in sorted(terms)])
        stats["postings"] += db.total_changes - start
        stats["translated"] += 1
    if edits:
        raise ValueError("Missing corrected JM senses: " + str(sorted(edits)))
    proposals.update(rerank(lookup, disputes(folder), pending, records))
    return stats, pending
