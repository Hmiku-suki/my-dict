"""Compile usage cards and audit full, independently addressable expression records."""
from collections import Counter, defaultdict
import csv
import re

from build_dictionary import ROOT, normalize
from jitendex import forms

TABLE = ROOT / "data/expressions-v1.tsv"
# JMdict tags describe the sense itself. An English multiword definition alone
# would also include technical terms, names and non-idiomatic explanations.
TAGS = {"expressions (phrases, clauses, etc.)", "idiomatic expression", "proverb", "yojijukugo"}
SKIP = {"archaic", "rare term", "obsolete term", "dated term", "historical term",
        "formal or literary term", "poetical term", "sensitive", "vulgar expression or word",
        "derogatory", "rude or X-rated term (not displayed in educational software)"}
KINDS = {"日常口语", "职场敬语", "生活场景", "网络用语", "游戏用语", "日语惯用语", "中文惯用语",
         "成语", "歇后语", "谚语", "四字熟语", "英语短语动词", "英语习语", "固定搭配"}
ZH = re.compile(r"[一-鿿]{2,16}")
EN = re.compile(r"[A-Za-z][A-Za-z' -]{1,58}[A-Za-z]")
KANJI = re.compile(r"[一-鿿々]+")
READING = re.compile(r"[ぁ-ゖー]{2,36}")


def reading_fits(spelling, kana):
    # Literal kana in a headword should survive in its reading. Kanji runs
    # may stand for an unknown number of syllables, so do not guess them.
    bare = re.sub("[、。!?]", "", normalize(spelling))
    chunks = re.split("([一-鿿々]+)", bare)
    pattern = "".join(".+" if i % 2 else re.escape(chunk) for i, chunk in enumerate(chunks))
    return bool(READING.fullmatch(kana) and re.fullmatch(pattern, kana))


def cards(path=TABLE):
    """Only curated complete forms are given editorial priority in Lookup.kt."""
    seen, pairs = set(), set()
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream, delimiter="\t")
        if next(rows, None) != "id kind zh ja kana en note aliases".split():
            raise ValueError("Invalid v1 expression header")
        for code, kind, zh, ja, kana, en, note, aliases in rows:
            words = (zh, ja, kana, en, *aliases.split("|"))
            pair = normalize(zh), normalize(ja)
            if (code in seen or not re.fullmatch(r"v1[0-9]{3}", code) or pair in pairs
                    or kind not in KINDS or not reading_fits(ja, kana)
                    or not re.search("[一-鿿]", zh) or not re.search("[ぁ-ヺ一-鿿]", ja)
                    or not re.search("[a-zA-Z]", en) or not re.search("[一-鿿]", note)
                    or any(not normalize(w) or w != w.strip() or re.search("[\x00-\x1f]", w) for w in (*words, note))):
                raise ValueError(f"Invalid or duplicate v1 expression: {code}")
            seen.add(code)
            pairs.add(pair)
            yield ("expr:" + code, kind + " · " + note, zh, "", en, "", ja, kana), sorted(set(map(normalize, words)))


def mixed_forms(spelling, reading):
    """Replace just one kanji run when intervening kana pin down *one* reading.

    Compare the leftmost and rightmost alignments over the same complete string.
    Never distribute a reading among individual kanji, e.g. 今日 or 大人.
    """
    text, kana = normalize(spelling), normalize(reading)
    if not re.fullmatch("[一-鿿々ぁ-ゖー]{3,26}", text) or not READING.fullmatch(kana):
        return
    runs = list(KANJI.finditer(text))
    if not 2 <= len(runs) <= 4:
        return
    short = re.fullmatch(KANJI.sub("(.+?)", text), kana)
    long = re.fullmatch(KANJI.sub("(.+)", text), kana)
    if short and long and short.groups() == long.groups():
        for match, sound in zip(runs, short.groups()):
            yield text[:match.start()] + sound + text[match.end():]


def eligible(label, zh, en, ja):
    """Return a headword, approved reading, and whole equivalent candidates."""
    tags = set(label.split(" · "))
    if not tags & TAGS or tags & SKIP or any(t in zh for t in ("暂译", "存疑", "名称直译")):
        return None
    head, kana = next(forms(ja))
    if len(normalize(head)) < 3 or not READING.fullmatch(normalize(kana)):
        return None
    chinese = [normalize(z) for z in zh.split("、") if ZH.fullmatch(z)]
    english = [normalize(e) for e in en.split(" / ") if EN.fullmatch(e)]
    if chinese and english:
        return head, kana, chinese, english


def linked(db, ordinal, keys):
    return any(db.execute("SELECT 1 FROM lookup WHERE term=? AND sense=?", (key, ordinal)).fetchone()
               for key in keys)


def audit(db):
    """For every counted expression require four exact routes to its *same* ID.

    Homographs count once. Treat different spellings of one entry as aliases, not
    independent expressions. This tests retrieval, not the translator's judgement.
    """
    spellings = set()
    records = 0
    counts = Counter()
    rows = db.execute("""SELECT ordinal,label,zh,en,ja FROM senses
        WHERE id GLOB 'jm:*' AND zh<>'' AND en<>'' AND ja<>'' ORDER BY ordinal""")
    for n, label, zh, en, ja in rows:
        choice = eligible(label, zh, en, ja)
        if not choice:
            continue
        head, kana, chinese, english = choice
        if not all(linked(db, n, keys) for keys in ([normalize(head)], [normalize(kana)], chinese, english)):
            continue
        records += 1
        spellings_for_entry = {normalize(form) for form, _ in forms(ja)}
        if spellings.isdisjoint(spellings_for_entry):
            counts[next((tag for tag in ("proverb", "yojijukugo", "idiomatic expression")
                         if tag in label.split(" · ")), "expression")] += 1
        spellings.update(spellings_for_entry)
    return {"groups": sum(counts.values()), "by_tag": dict(counts), "verified_records": records}


def add_variants(db):
    """Add mixed kanji/kana search keys to gaps only, keeping old exact lists intact."""
    candidates = defaultdict(list)
    rows = db.execute("""SELECT ordinal,id,label,zh,en,ja FROM senses
        WHERE id GLOB 'jm:*' AND zh<>'' AND en<>'' AND ja<>'' ORDER BY ordinal""")
    for n, wid, label, zh, en, ja in rows:
        choice = eligible(label, zh, en, ja)
        if choice:
            head, kana = choice[:2]
            for key in mixed_forms(head, kana):
                candidates[key].append((wid.rsplit(":", 1)[0], n))
    additions = []
    for key, items in candidates.items():
        if len({source for source, _ in items}) == 1 and not db.execute(
                "SELECT 1 FROM lookup WHERE term=?", (key,)).fetchone():
            additions.extend((key, n) for _, n in items)
    db.executemany("INSERT INTO lookup VALUES (?,?)", sorted(additions))
    return len({key for key, _ in additions})


def apply(db):
    """Append without renumbering the v0.9 inventory. Caller owns the transaction."""
    added = Counter()
    entries = []
    for record, keys in cards():
        n = db.execute("INSERT INTO senses(id,label,zh,pinyin,en,ipa,ja,kana) VALUES(?,?,?,?,?,?,?,?)",
                       record).lastrowid
        db.executemany("INSERT INTO lookup VALUES(?,?)", [(key, n) for key in keys])
        added[record[1].split(" · ")[0]] += 1
        entries.extend((key, n) for key in keys)
    # Reuse, rather than duplicate, the existing 猫をかぶる card.
    old = db.execute("""SELECT ordinal FROM senses WHERE id='expr:193'
                        AND zh='装乖' AND ja='猫をかぶる' AND en='pretend to be meek'""").fetchone()
    if old:
        alias = normalize("put on an innocent act")
        db.execute("INSERT OR IGNORE INTO lookup VALUES(?,?)", (alias, old[0]))
        entries.append((alias, old[0]))
    if any(not linked(db, n, [key]) for key, n in entries):
        raise ValueError("Missing expression route")
    variants = add_variants(db)
    return {**audit(db), "added": sum(added.values()), "by_kind": dict(added),
            "keys": len(set(key for key, _ in entries)), "postings": len(entries), "mixed_keys": variants}
