"""Recover complete senses when editions differ. Keep disputed glosses out of the evidence."""
from collections import Counter, defaultdict
import csv
import re
import unicodedata

from jitendex import BAD, HAN, forms


def disputes(folder):
    """The upstream report describes fields, not necessarily every sense of an entry."""
    blocked = defaultdict(set)
    with (folder / "jitendex-review.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            seq = int(row["jmdict_id"])
            if row["kind"] in ("xref", "example"):
                continue
            # Unscoped flags block the entire ID.
            blocked[seq].add(row["source_en"].strip().casefold() if row["kind"] == "gloss" else "")
    return blocked


def signature(text):
    value = " ".join(unicodedata.normalize("NFKC", text).lower().split()).strip(" .")
    return re.sub(r"\((?:e\.g\.|esp\.) ", "(", value.replace("’", "'"))


def compatible(new, old):
    """Only accept an unchanged whole gloss, avoiding conflicting contexts or negations."""
    if old == new:
        return 3
    before, after = [tuple(map(signature, v.split(" / "))) for v in (old, new)]
    if before == after:
        return 2
    common = set(before) & set(after)
    negation = r"\b(?:not|without|never)\b"
    if bool(re.search(negation, new.lower())) != bool(re.search(negation, old.lower())):
        return 0
    if not common:
        return 0
    if not any(len(w) >= 3 and w not in ("one", "the", "etc", "thing", "something") for w in common):
        return 0
    if set(before) <= set(after):
        return 2  # all original English glosses remain in one sense
    # Never transfer a translation containing glosses dropped in a later split.
    return 0


def agree(variants):
    """Count votes by spelling/reading, never by repetition of a translation."""
    votes = Counter()
    for group in variants:
        for gloss in set(group):
            votes[gloss] += 1
    if not votes:
        return ""
    # Preserve the original ordering of alternatives.
    words = dict.fromkeys(w for group in variants for w in group if votes[w]*2 > len(variants))
    if words:
        return "、".join(words)
    # Ignore numbering and purely typographical differences only.
    clean = [set(re.sub(r"^[①-⑳]\s*", "", w).strip("。 ") for w in group) for group in variants]
    shared = set.intersection(*clean)
    return "、".join(sorted(shared))


def rerank(lookup, blocked, records, inventory):
    """Return ID -> (Chinese, method). Neither English-only nor positional alignment is sufficient."""
    wanted = {int(r[0].split(":")[1]) for r in records}
    index = defaultdict(list)
    for (seq, form, reading, english), options in lookup.items():
        if seq in wanted:
            index[seq, form, reading].append((english, options))
    senses = defaultdict(list)
    for _, wid, word, english in inventory:
        seq = int(wid.split(":")[1])
        if seq in wanted:
            senses[seq].append((wid, set(forms(word)), english))

    answers = {}
    for wid, word, english, _ in records:
        seq = int(wid.split(":")[1])
        flags = blocked.get(seq, set())
        if "" in flags or flags.intersection(g.strip().casefold() for g in english.split(" / ")):
            continue
        candidates = defaultdict(list)
        for form, reading in dict.fromkeys(forms(word)):
            for old, options in index.get((seq, form, reading), ()):
                if len(options) == 1 and not flags.intersection(g.strip().casefold() for g in old.split(" / ")):
                    candidates[old].append(next(iter(options)))
        scores = {old: compatible(english, old) for old in candidates}
        best = max(scores.values(), default=0)
        if not best or list(scores.values()).count(best) != 1:
            continue
        source = next(k for k in scores if scores[k] == best)
        # An old sense must not be assigned to two current senses after a split.
        allowed = set(forms(word))
        if any(other != wid and allowed & spellings and compatible(en, source) >= best
               for other, spellings, en in senses[seq]):
            continue
        translation = agree(candidates[source])
        if translation and HAN.search(translation) and not BAD.search(translation):
            answers[wid] = translation, ("edition" if best < 3 else "agreement")
    return answers
