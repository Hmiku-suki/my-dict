"""Project a third language only when BOTH existing fields match one aligned sense."""
from collections import Counter
import csv
import re

from build_dictionary import normalize
from jitendex import forms

PATTERNS = [re.compile(r"[一-鿿]{2,16}"), re.compile(r"[A-Za-z][A-Za-z '-]{1,59}"),
            re.compile(r"[一-鿿ぁ-ヺ々ー]{2,24}")]
FIELDS = ("zh", "en", "ja")


def anchors(rows):
    # Never join two records by a shared English string. A competing translation
    # invalidates the whole key, even if the first candidate is more frequent.
    table = {}
    for wid, zh, en, ja in rows:
        form, _ = next(forms(ja))
        values = (zh, en, form)
        if not all(pattern.fullmatch(word) for pattern, word in zip(PATTERNS, values)):
            continue
        for i, word in enumerate(values):
            key = values[:i] + ("",) + values[i+1:]
            if key not in table:
                table[key] = word, wid
            elif table[key] and table[key][0] != word:
                table[key] = None
    return table


def augment(db, path):
    # Only already resolved JM records are evidence. New matches cannot feed
    # another pass. Keep original pronunciations, spelling, ID and constraints.
    table = anchors(db.execute("""SELECT id,zh,en,ja FROM senses WHERE id GLOB 'jm:*'
                           AND zh<>'' AND zh NOT LIKE '%、%' AND en NOT LIKE '% / %' ORDER BY ordinal"""))
    rows = db.execute("""SELECT ordinal,id,zh,en,ja FROM senses WHERE
        (id GLOB 'cc:*' OR id GLOB 'w[zj][ezj]:*') AND
        (zh<>'')+(ja<>'')+(en<>'')=2 AND label NOT LIKE '% · 古%' AND
        label NOT LIKE '% · 旧%' AND label NOT LIKE '% · 罕%' AND label NOT LIKE '% · 方言%'
        ORDER BY ordinal""")
    stats = Counter()
    changes = []
    for idx, wid, zh, en, ja in rows:
        key = (zh.split("／")[0] if wid.startswith("cc:") else zh.removesuffix("。"), en, ja.removesuffix("。"))
        hit = table.get(key)
        if hit:
            word, evidence = hit
            changes.append((idx, wid, evidence, FIELDS[key.index("")], word))
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(("id", "evidence", "field"))
        for idx, wid, evidence, field, word in changes:
            db.execute(f"UPDATE senses SET {field}=? WHERE ordinal=?", (word, idx))
            db.execute("INSERT OR IGNORE INTO lookup VALUES(?,?)", (normalize(word), idx))
            writer.writerow((wid, evidence, field))
            stats[field] += 1
    return dict(stats)
