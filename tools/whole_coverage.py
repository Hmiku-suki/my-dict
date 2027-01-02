"""Replay lexical completions and the separate index of multilingual names."""
from collections import Counter
import re

from bridge import Simplify
from build_dictionary import ROOT, normalize
from search_links import records
from supplement import fingerprint

LABELS = ROOT / "data/entity-labels.tsv.gz"
LINKS = ROOT / "data/whole-links.tsv.gz"
LABEL_HEADER = "id zh en ja keys"
LINK_HEADER = "id fingerprint field value method evidence scores"
FIELDS = ("zh", "en", "ja")
SCRIPT = tuple(map(re.compile, (r"[一-鿿]", "[a-zA-Z]", "[一-鿿ぁ-ヺ]")))


def names(db, path=LABELS):
    """Keys are a bitset over the original labels and a CC-CEDICT simplified alias.
    Only unambiguous keys absent from all previous packs may be added.
    """
    simplify = Simplify(db)
    start = db.execute("SELECT count(*) FROM senses").fetchone()[0]
    db.execute("CREATE TEMP TABLE new_keys(term TEXT PRIMARY KEY, sense INTEGER) WITHOUT ROWID")
    counts = Counter()
    for ordinal, row in enumerate(records(path, LABEL_HEADER), start + 1):
        qid, zh, en, ja, bits = row.values()
        mask = int(bits)
        if (not re.fullmatch(r"Q[1-9][0-9]*", qid) or not 1 <= mask < 16 or
                not all(pattern.search(text) and text.strip() == text and len(text) <= limit
                        for text, pattern, limit in zip((zh, en, ja), SCRIPT, (30, 67, 36))) or
                db.execute("SELECT 1 FROM senses WHERE id=?", ("term:" + qid,)).fetchone()):
            raise ValueError("Bad or repeated entity " + qid)
        labels = (zh, en, ja, simplify(zh))
        keys = {normalize(t) for i, t in enumerate(labels) if mask & (1 << i)}
        if any(len(key) < 2 for key in keys):
            raise ValueError("Invalid lookup key for " + qid)
        db.execute("INSERT INTO senses VALUES (?,?,?,?,?,?,?,?,?)",
                   (ordinal, "wd:" + qid, "对照 · 名称对照", zh, "", en, "", ja, ""))
        db.executemany("INSERT INTO new_keys VALUES (?,?)", ((t, ordinal) for t in keys))
        counts[len(keys)] += 1
    # Check disjointness once, before copying any postings.
    if db.execute("SELECT term FROM new_keys INTERSECT SELECT term FROM lookup LIMIT 1").fetchone():
        raise ValueError("Name would shadow an existing lookup")
    db.execute("INSERT INTO lookup SELECT term,sense FROM new_keys ORDER BY term")
    db.execute("DROP TABLE new_keys")
    return dict(added=sum(counts.values()), keys=sum(k * n for k, n in counts.items()),
                by_keys={str(k): n for k, n in sorted(counts.items())})


def relation(wid, zh, en, ja):
    """Whole grammatical or spelling references only, never fragments."""
    if wid.startswith("cc:"):
        match = re.fullmatch(
            r"(used in|erhua variant of|erhua form of|also written as|archaic variant of) "
            r"([一-鿿㐀-䶿]{1,22})(?:\|([一-鿿㐀-䶿]+))?\[[^\[\]]+\]", en)
        if match:
            endings = {"used in": "という語に使われる字", "erhua variant of": "の児化形",
                       "erhua form of": "の児化形", "also written as": "とも書く",
                       "archaic variant of": "の古い異体字"}
            return "「" + (match[3] or match[2]) + "」" + endings[match[1]]
    elif wid.startswith("wje:"):
        match = re.fullmatch(r"([a-zA-Z][a-zA-Z ’'-]{0,54}?) *の廃用。?", ja)
        if match:
            return match[1] + " 的废弃形式"
    elif wid.startswith("wze:"):
        match = re.fullmatch(r"([A-Za-z][A-Za-z ’'-]{0,54})的舊寫法。?", zh)
        if match:
            return "「" + match[1] + "」の旧表記"
        match = re.fullmatch(r"[一-鿿]{2,28}（([a-zA-Z][a-zA-Z '-]{2,72})之缩写）", zh)
        if match:
            return "「" + match[1] + "」の略称"
    elif wid.startswith("wjz:"):
        match = re.fullmatch("「([一-鿿]{1,15})」の児化。?", ja)
        if match:
            return "erhua form of " + match[1]


def check_link(row, words):
    wid, _, field, text, method, evidence, scores = row.values()
    if (field not in FIELDS or not SCRIPT[FIELDS.index(field)].search(text)
            or not text.strip() == text or len(text) > 96
            or any(s in text for s in ("存疑", "暂译", "待译", "待核", "�"))):
        raise ValueError("Invalid translation for " + wid)
    if method == "relation":
        if text != relation(wid, *words) or evidence != "source" or scores != "-":
            raise ValueError("Invalid relational gloss for " + wid)
        return
    refs = evidence.split(",")
    if (method not in ("joint", "triangle", "gloss", "head", "model")
            or not 1 <= len(refs) <= 3 or len(set(refs)) != len(refs) or wid in refs
            or any(not re.fullmatch(r"[A-Za-z0-9:-]+", ref) for ref in refs)
            or method == "triangle" and len(refs) < 2):
        raise ValueError("Invalid evidence for " + wid)
    # Dictionary references are mandatory, including when a model agrees.
    score, left, right, mt_left, mt_right, head, gloss, pair, margin = map(float, scores.split(","))
    if (not 0 <= score <= 2 or not 0 <= margin <= 2
            or not all(0 <= s <= 1.001 for s in (head, gloss, pair))
            or not all(0 <= n <= 46 and n.is_integer() for n in (left, right))
            or not all(-2 <= s <= 0 for s in (mt_left, mt_right))
            or method == "triangle" and (not left or not right or score < .55)
            or method == "model" and (not (left or right) or max(mt_left, mt_right) <= -1.2
                                      or score < .50 or min(head, gloss) < .37)
            or method == "head" and (not left or score < .575 or gloss < .604 or head < .544)
            or method == "gloss" and (not right or score < .578 or head < .455 or gloss < .46 or pair < .35)):
        raise ValueError("Invalid evidence scores for " + wid)


def fill(db, rows):
    from search_coverage import backlog

    seen = {r["id"] for r in backlog()}
    counts, languages = Counter(), Counter()
    changes = []
    for row in rows:
        wid, field = row["id"], row["field"]
        original = db.execute("SELECT label,zh,pinyin,en,ipa,ja,kana FROM senses WHERE id=?", (wid,)).fetchone()
        if wid in seen or not original or fingerprint(*original) != row["fingerprint"]:
            raise ValueError("Stale, repeated or suspended sense " + wid)
        seen.add(wid)
        words = list(original[1::2])
        if [k for k, t in zip(FIELDS, words) if not t] != [field]:
            raise ValueError("Expected a single missing language for " + wid)
        check_link(row, words)
        words[FIELDS.index(field)] = row["value"]
        changes.append((*words, wid))
        counts[row["method"]] += 1
        languages[field] += 1
    db.executemany("UPDATE senses SET zh=?,en=?,ja=?,label=label||' · 参考补译' WHERE id=?", changes)
    return dict(added=len(changes), methods=dict(counts), fields=dict(languages))


def expressions(db, path=ROOT / "data/word-before-name.tsv"):
    """New, authored senses for everyday expressions that otherwise resolve to names alone."""
    count = 0
    for row in records(path, "id key label zh en ja kana"):
        wid, key, label, zh, en, ja, kana = row.values()
        term = normalize(key)
        previous = db.execute("""SELECT id FROM lookup JOIN senses ON ordinal=sense
                                 WHERE term=?""", (term,)).fetchall()
        if (not re.fullmatch(r"expr:n[0-9]{3}", wid) or not label or not kana
                or not all(p.search(t) for p, t in zip(SCRIPT, (zh, en, ja)))
                or not any(term in normalize(t) for t in (zh, en, ja))
                or not previous or any(not source.startswith("wd:") for source, in previous)):
            raise ValueError("Expected a name-only key for " + wid)
        idx = db.execute("""INSERT INTO senses(id,label,zh,pinyin,en,ipa,ja,kana)
                         VALUES(?,?,?,'',?,'',?,?)""", (wid, label, zh, en, ja, kana)).lastrowid
        db.execute("INSERT INTO lookup VALUES(?,?)", (term, idx))
        count += 1
    return count


def validate_totals(total, complete, stage):
    original = stage.get("original", {})
    new = stage.get("names", {}).get("added", 0)
    added = stage.get("added", 0)
    extra = stage.get("expressions", 0)
    if (not new or not added or not 0 < complete <= total or 5 * complete < 4 * total
            or total != original.get("records", 0) + new + extra
            or complete != original.get("complete", 0) + added + new + extra
            or added != sum(stage.get("fields", {}).values())
            or added != sum(stage.get("methods", {}).values())):
        raise ValueError("Expected >=80% three-way coverage with separate lexical and name totals")


def apply(db):
    total, complete = db.execute(
        "SELECT count(*),sum(zh<>'' AND en<>'' AND ja<>'') FROM senses").fetchone()
    changes = fill(db, records(LINKS, LINK_HEADER))
    from verify_whole_links import verify
    verify(db)
    inventory = names(db)
    return dict(original=dict(records=total, complete=complete), names=inventory,
                expressions=expressions(db), **changes)
