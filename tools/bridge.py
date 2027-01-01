"""Use every language pair as evidence, but never pivot through a single language."""
from collections import Counter, defaultdict
import re

from jitendex import forms


class Simplify:
    """Only use unique traditional -> simplified correspondences from the locked CC-CEDICT."""
    def __init__(self, db):
        words = defaultdict(set)
        for row, in db.execute("SELECT zh FROM senses WHERE id GLOB 'cc:*'"):
            parts = row.split("／")
            if len(parts) == 2:
                words[parts[1]].add(parts[0])
        self.words = {k: next(iter(v)) for k, v in words.items() if len(v) == 1}
        self.chars = str.maketrans({k: v for k, v in self.words.items() if len(k) == len(v) == 1})

    def __call__(self, word):
        return self.words.get(word) or word.translate(self.chars)


# All matches use complete lexical alternatives. Do not take arbitrary tokens
# from definitions, examples, qualifiers, cross-references or etymologies.
ZH = re.compile(r"[一-鿿]{1,16}")
JA = re.compile(r"[一-鿿ぁ-ヺ々ー・]{1,26}")
EN = re.compile(r"[A-Za-z][A-Za-z' -]{1,59}")
AVOID = re.compile(r"^(?:CL:|see |also written |variant of |old variant |abbr\. |surname |used in |同上|參見|参见|見よ)")
CJK_SEP = re.compile("、")
FIELDS = ("zh", "en", "ja")
SKIP = (" · 古", " · 旧", " · 罕", " · 方言", " · 贬", " · 粗俗", "archaic", "obsolete", "rare term")


def unique(items):
    return tuple(dict.fromkeys(items))


def terms(simplify, wid, zh, en, ja):
    zh, ja = zh.removesuffix("。"), ja.removesuffix("。")
    zh = zh.split("／")[0] if wid.startswith("cc:") else zh
    z = unique(simplify(w.strip()) for w in CJK_SEP.split(zh)
               if ZH.fullmatch(w.strip()) and not AVOID.match(w.strip()))
    parts = en.split(", ") if wid.startswith("wn:") else en.split(" / ")
    e = unique(w.removeprefix("to ").strip().replace("’", "'") for w in parts
               if EN.fullmatch(w.replace("’", "'")) and not AVOID.match(w))
    if wid.startswith("jm:"):
        words = (w for w, _ in forms(ja))
    else:
        words = (w.strip() for w in CJK_SEP.split(ja))
    j = unique(w for w in words if JA.fullmatch(w) and "をいう" not in w
               and not w.endswith(("のこと", "である", "という")) and not AVOID.match(w))
    return z, e, j


def projections(groups, missing):
    left, right = (groups[i] for i in range(3) if i != missing)
    if len(left) * len(right) > 48:
        return
    for a in left:
        for b in right:
            if len(a) == len(b) == 1:
                continue
            yield a, b


def bilingual(db, simplify):
    for wid, label, zh, en, ja in db.execute("""SELECT id,label,zh,en,ja FROM senses
            WHERE (zh='')+(en='')+(ja='')=1 ORDER BY ordinal"""):
        if any(s in label for s in SKIP):
            continue
        missing = (zh, en, ja).index("")
        groups = terms(simplify, wid, zh, en, ja)
        if sum(map(bool, groups)) == 2:
            yield wid, missing, groups


def direct_records(db, simplify):
    # The 0.7 projected bilingual rows must never become new sources.
    for wid, label, zh, en, ja in db.execute("""SELECT id,label,zh,en,ja FROM senses
            WHERE (id GLOB 'jm:*' OR id GLOB 'wt?:*' OR id GLOB 'expr:*' OR instr(id,':')=0)
            AND zh<>'' AND en<>'' AND ja<>'' ORDER BY ordinal"""):
        if any(s in label for s in SKIP):
            continue
        groups = terms(simplify, wid, zh, en, ja)
        if all(groups):
            yield wid, groups


def aligned(db, simplify, tables, entities):
    yield from direct_records(db, simplify)
    for line, group, en, zh, ja in tables:
        z = unique(simplify(w) for w in zh)
        if len(z) <= 3 and len(ja) <= 3:
            yield f"we:{line}:{group}", (z, (en,), tuple(ja))
    for qid, zh, en, ja, _ in entities:
        if not (ZH.fullmatch(zh) and EN.fullmatch(en) and JA.fullmatch(ja)):
            continue
        # Wikipedia capitalizes the first letter. Preserve acronyms and other capitals.
        keys = (en, en.lower()) if en[1:].islower() and len(en) >= 4 else (en,)
        yield qid, ((simplify(zh),), keys, (ja,))


def intersection(a, b):
    # Keep only whole alternatives supported by BOTH alignments, in source order.
    return tuple(word for word in a if word in b)


def resolve_candidates(row, candidates):
    target, groups = row
    hits = [candidates[target][p] for p in projections(groups, target) if p in candidates[target]]
    if not hits:
        return
    values, evidence = hits[0]
    for other, _ in hits[1:]:
        values = intersection(values, other)
    if not values:
        return False
    return (" / " if target == 1 else "、").join(values), evidence


def put(table, key, words, evidence):
    if key in table:
        existing, source = table[key]
        table[key] = intersection(existing, words), source
    else:
        table[key] = words, evidence


def complete(db, simplify, tables, entities, disputed):
    rows = {wid: (target, groups) for wid, target, groups in bilingual(db, simplify)}
    wanted = [set() for _ in FIELDS]
    for target, groups in rows.values():
        wanted[target].update(projections(groups, target))
    candidates = [{} for _ in FIELDS]
    for evidence, groups in aligned(db, simplify, tables, entities):
        for target in range(3):
            # Synonyms within one explicitly delimited sense are alternatives.
            # Never concatenate translations from different senses.
            values = groups[target]
            if evidence.startswith("Q") or (target == 2 and evidence.startswith("jm:")):
                values = values[:1]
            if len(values) > 5:
                continue
            equivalent = (" / " if target == 1 else "、").join(values)
            if len(equivalent) > 72:
                continue
            for key in projections(groups, target):
                if key in wanted[target]:
                    put(candidates[target], key, values, evidence)
    for wid, row in rows.items():
        hit = resolve_candidates(row, candidates)
        if hit is False:
            disputed.add(wid)
        elif hit:
            yield wid, FIELDS[row[0]], *hit


def triangle(db, simplify, reserved):
    """Accept a single three-edge cycle. No proposed translation may supply an edge."""
    edges = [defaultdict(dict) for _ in range(6)]
    directions = ((1, 2), (0, 2), (0, 1))
    # Only direct lexical pairs from the ORIGINAL bilingual records are edges.
    # E.g. a Japanese word gloss and a separate Chinese English entry can verify
    # a Japanese equivalent of a Chinese word already carrying that English gloss.
    for wid, label, zh, en, ja in db.execute("""SELECT id,label,zh,en,ja FROM senses WHERE
              id GLOB 'cc:*' OR id GLOB 'jm:*' OR id GLOB 'w[zj][ezj]:*' ORDER BY ordinal"""):
        if any(t in label for t in SKIP):
            continue
        source = wid.split(":")[0]
        k = {"jm": 0, "cc": 2, "wje": 0, "wze": 2, "wzj": 1, "wjz": 1}.get(source)
        if k is None:
            continue
        groups = terms(simplify, wid, zh, en, ja)
        a, b = directions[k]
        if not groups[a] or not groups[b]:
            continue
        if source == "cc" and len(groups[1]) > 3:
            continue
        if source.startswith("w") and any(c in zh+ja for c in "；;（(，,"):
            continue
        for left, right in projections(groups, k):
            if len(left) < 2 or len(right) < 2:
                continue
            edges[k*2][left].setdefault(right, wid)
            edges[k*2+1][right].setdefault(left, wid)
    for wid, target, groups in bilingual(db, simplify):
        if wid in reserved:
            continue
        a, b = directions[target]
        found = {}
        for left, right in projections(groups, target):
            x = edges[b*2 + (a > target)].get(left)
            y = edges[a*2 + (b > target)].get(right)
            if not x or not y or max(len(x), len(y)) > 16:
                continue
            for word in x.keys() & y.keys():
                found[word] = x[word], y[word]
        if len(found) == 1:
            word, pair = next(iter(found.items()))
            yield wid, FIELDS[target], word, "+".join(pair)


def ambiguous_synsets(db, simplify):
    """Even the same two words can describe distinct WordNet concepts, e.g. pick/ピック."""
    counts = [Counter() for _ in FIELDS]
    pending = []
    for wid, zh, en, ja in db.execute("SELECT id,zh,en,ja FROM senses WHERE id GLOB 'wn:*'"):
        groups = terms(simplify, wid, zh, en, ja)
        for target in (0, 2):
            counts[target].update(set(projections(groups, target)))
        if (zh, en, ja).count("") == 1:
            pending.append((wid, (zh, en, ja).index(""), groups))
    return {wid for wid, target, groups in pending
            if any(counts[target][key] > 1 for key in projections(groups, target))}
