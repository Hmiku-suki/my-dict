"""Independently check frozen dictionary evidence against the completed database.

This verifies literal correspondences. It cannot resolve sense ambiguity.
"""
from collections import defaultdict
from contextlib import closing
import re
import sqlite3

from bridge import Simplify
from build_dictionary import ROOT
from search_links import records
from supplement import fingerprint
from whole_coverage import check_link, FIELDS, LINKS, LINK_HEADER

PROOFS = ROOT / "data/evidence/whole-sources.tsv.gz"


def forms(wid, lang, text, simplify):
    if lang == "zh" and wid.startswith("cc:"):
        text = text.split("／")[0]
    if lang == "en":
        text = re.sub(r"(?<=\w) \([^()]*\)(?= / |; |$)", "", text)
    text = re.sub(r"^(?:[〔〈（(【][^〕〉)）】]+[〕〉)）】] *|[名他自形副动五サ一上·]{1,10} )*", "", text)
    for word in re.split(r" / |、|，|；|; |。|, ", text)[:4]:
        word = re.sub(" +", " ", word.strip(" ;、。.,，!！＊*"))
        if lang == "zh":
            word = simplify(word)
        elif lang == "en":
            word = re.sub("^(a|the|an|to) ", "", word, flags=re.I)
        if word:
            yield word


def verify(db):
    simplify = Simplify(db)
    sources = defaultdict(set)
    for row in records(PROOFS, "id zh en ja"):
        sources[row["id"]].add(tuple(row[k] for k in FIELDS))
    used = set()
    seen = set()
    for row in records(LINKS, LINK_HEADER):
        wid = row["id"]
        field = FIELDS.index(row["field"])
        data = db.execute("SELECT label,zh,pinyin,en,ipa,ja,kana FROM senses WHERE id=?", (wid,)).fetchone()
        if (not data or wid in seen or not data[0].endswith(" · 参考补译")
                or data[1 + field * 2] != row["value"]):
            raise ValueError("Missing or duplicate result for " + wid)
        seen.add(wid)
        original = list(data)
        original[0] = original[0].removesuffix(" · 参考补译")
        original[1 + field * 2] = ""
        if fingerprint(*original) != row["fingerprint"]:
            raise ValueError("Unexpected original fields for " + wid)
        check_link(row, original[1::2])
        if row["method"] == "relation":
            continue
        terms = [set(forms(wid, lang, text, simplify)) for lang, text in zip(FIELDS, original[1::2])]
        matched = set()
        for ref in row["evidence"].split(","):
            found = False
            for group in sources[ref]:
                if group[field] != row["value"]:
                    continue
                hits = {i for i in range(3) if group[i] in terms[i]}
                if hits:
                    matched.update(hits)
                    used.add((ref, group))
                    found = True
            if not found:
                raise ValueError(f"No supporting terms for {wid} from {ref}")
        if row["method"] in ("joint", "triangle") and len(matched) != 2:
            raise ValueError("Missing second language for " + wid)
    if not seen or len(used) != sum(map(len, sources.values())):
        raise ValueError("Empty or unused proofs")
    print(f"Checked {len(seen)} changes against {len(used)} source fragments and explicit relational glosses.")


if __name__ == "__main__":
    path = ROOT / "build/lexicon/trilingual.db"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        verify(connection)
