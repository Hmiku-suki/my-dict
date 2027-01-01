"""Expose previously unreachable forms with unambiguous, same-sense translation tables."""
import re

from bridge import Simplify
from build_dictionary import normalize


def apply(db, tables):
    simplify = Simplify(db)
    candidates, postings, seen = [], [], set()
    for line, group, en, zh, ja in tables:
        # Do not flatten synonyms from different language lists into a Cartesian product.
        words = {simplify(s) for s in zh}
        if len(words) != 1 or len(set(ja)) != 1:
            continue
        z, j = words.pop(), ja[0]
        if (min(len(z), len(j), len(en)) < 2 or len(en) > 48 or
                not re.fullmatch("[A-Za-z]+(?:[ ’'-][A-Za-z]+)*", en)):
            continue
        terms = sorted({normalize(t) for t in (en, z, j, *zh)})
        if len(terms) < 2 or (z, en, j) in seen:
            continue
        # A new directional lookup is useful. Re-indexing an old list can damage its ranking.
        available = [k for k in terms if not db.execute("SELECT 1 FROM lookup WHERE term=?", (k,)).fetchone()]
        if not available:
            continue
        seen.add((z, en, j))
        candidates.append(((f"we:{line}:{group}", "同义项对译", z, "", en, "", j, ""), available))

    for row, keys in candidates:
        n = db.execute("INSERT INTO senses(id,label,zh,pinyin,en,ipa,ja,kana) VALUES(?,?,?,?,?,?,?,?)", row).lastrowid
        postings.extend((k, n) for k in keys)
    db.executemany("INSERT INTO lookup VALUES(?,?)", sorted(postings))
    return {"added": len(candidates), "keys": len({k for k, n in postings}), "postings": len(postings)}
