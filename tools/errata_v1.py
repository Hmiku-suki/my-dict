"""Corrections following a pilot sample, also covering related polysemous entries."""
from collections import Counter
import csv
import re

from build_dictionary import normalize, ROOT
from supplement import fingerprint

PATH = ROOT / "data/errata-v1.tsv"


def apply(db, path=PATH):
    seen, replacements, retired, additions = set(), [], set(), set()
    fields = Counter()
    with path.open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file, delimiter="\t")
        if next(rows, None) != "id fingerprint zh en ja retire".split():
            raise ValueError("Invalid errata header")
        for wid, sig, z, e, j, keys in rows:
            row = db.execute("SELECT ordinal,label,zh,pinyin,en,ipa,ja,kana FROM senses WHERE id=?", (wid,)).fetchone()
            if (wid in seen or not row or fingerprint(*row[1:]) != sig or
                    any(not s.strip() or re.search("[\\x00-\\x1f]", s) for s in (z, e, j, keys))):
                raise ValueError("Review stale or duplicate correction: " + wid)
            seen.add(wid)
            ordinal, old = row[0], row[2::2]
            new = tuple(a if b == "-" else b for a, b in zip(old, (z, e, j)))
            if old == new or not all(old):
                raise ValueError("Expected an edited trilingual record: " + wid)
            fields.update(k for k, x, y in zip(("zh", "en", "ja"), old, new) if x != y)
            replacements.append((*new, ordinal))
            if keys != "-":
                retired.update((normalize(t), ordinal) for t in keys.split("|"))
            for before, after in zip(old, new):
                if before != after and re.fullmatch("[一-鿿]{2,9}", after):
                    additions.add((normalize(after), ordinal))
    start = db.total_changes
    db.executemany("DELETE FROM lookup WHERE term=? AND sense=?", sorted(retired))
    removed = db.total_changes - start
    start = db.total_changes
    db.executemany("""INSERT INTO lookup SELECT ?,? WHERE NOT EXISTS
                      (SELECT 1 FROM lookup WHERE term=?)""", ((k, n, k) for k, n in sorted(additions)))
    added = db.total_changes - start
    db.executemany("UPDATE senses SET zh=?,en=?,ja=? WHERE ordinal=?", replacements)
    needed = {r[-1] for r in replacements}
    for n, in db.execute("SELECT sense FROM lookup"):
        needed.discard(n)
        if not needed:
            break
    if needed:
        raise ValueError("Orphaned corrections: " + str(needed))
    return dict(corrected=len(replacements), fields=dict(fields), removed=removed, added=added)
