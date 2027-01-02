"""Blind meaning checks on additions to the fixed P3 inventory only."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import fixed_core as core
from review_kit import clean
from sense_review import PER_GROUP, choose, export, ratings, score

SEED = "sanyu-p3-01"
SUBJECTS = {
    "med": "医学", "law": "法律与金融", "sci": "计算机及基础学科",
    "taxa": "生物分类", "geo": "地理", "local": "中日独立词网",
}


def admitted(sources, changes):
    """An ID is sampled once, even if it has two new glosses or several citations."""
    for row in sources:
        proof = json.loads(row["evidence"])
        if "subject" not in proof:
            continue
        wid = row["id"]
        if wid not in changes:
            raise ValueError("Unmatched P3 evidence " + wid)
        yield SUBJECTS[proof["subject"]], wid


def draw(db, sources, changes, limit=PER_GROUP):
    if limit <= 0:
        raise ValueError("Invalid sample size")
    population, selected = choose(admitted(sources, changes), limit, seed=SEED)
    if not selected or len(selected) != sum(min(n, limit) for n in population.values()):
        raise ValueError("Empty sample or duplicate blind ID")
    cards = {}
    for code, (_, wid) in selected.items():
        row = db.execute("""SELECT label,zh,pinyin,en,ipa,ja,kana
                            FROM senses WHERE id=? AND ordinal<=?""", (wid, core.SIZE)).fetchone()
        if not row:
            raise ValueError("Outside original dictionary " + wid)
        label, zh, pinyin, en, definition, ja, kana = row
        change = changes[wid]
        if any(not value or change[lang] not in ("", value)
               for lang, value in zip(core.FIELDS, (zh, en, ja))):
            raise ValueError("Stale translation " + wid)
        # Removing the proposed fields must restore the exact source sense.
        original = list(row)
        for index, lang in enumerate(core.FIELDS):
            if change[lang]:
                original[1 + 2 * index] = ""
        original[0] = label.removesuffix(" · 参考补译")
        core.check_values(change, tuple(original))
        source = wid.partition(":")[0]
        context = {"wn": definition, "cow": pinyin, "wnja": kana, "cc": pinyin}.get(source, "")
        reading = "" if source == "wnja" else kana
        cards[code] = (code, *map(clean, (ja, reading, en, zh, context)))
    return population, selected, cards


def audit(population, selected, first, second):
    report = score(population, selected, first, second)
    counts = Counter((first[code], second[code]) for code in selected)
    report["sample"] = len(selected)
    report["both_correct"] = counts["正确", "正确"]
    report["unanimous"] = sum(n for (a, b), n in counts.items() if a == b and a not in ("", "待定"))
    report["flagged"] = sorted(c for c in selected if first[c] != "正确" or second[c] != "正确")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("build/lexicon/trilingual.db"))
    parser.add_argument("--out", type=Path, default=Path("build/p3-review"))
    parser.add_argument("--limit", type=int, default=PER_GROUP)
    parser.add_argument("--score", nargs=2, type=Path, metavar=("A", "B"))
    args = parser.parse_args()
    changes = {row["id"]: row for row in core.completions()}
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        core.inventory(db)
        pop, sample, cards = draw(db, core.records(core.SOURCES, "id evidence"), changes, args.limit)
    if args.score:
        if args.score[0].samefile(args.score[1]):
            parser.error("Separate reviewers required")
        result = audit(pop, sample, *(ratings(path, cards) for path in args.score))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        args.out.mkdir(parents=True, exist_ok=False)
        export(args.out, pop, sample, cards, seed=SEED)
        print(len(cards), "sampled", pop)


if __name__ == "__main__":
    main()
