"""Blind meaning checks on additions to the fixed P3 inventory only."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

import fixed_core as core
from review_kit import clean
from sense_review import PER_GROUP, RATINGS, choose, export, ratings, score

SEED = "sanyu-p3-01"
SUBJECTS = {
    "med": "医学", "law": "法律与金融", "sci": "计算机及基础学科",
    "general": "其他领域", "taxa": "生物分类", "geo": "地理", "local": "中日独立词网",
    "loan": "日语外来词", "bio": "原有历史人物",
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


def exclusions(paths):
    seen = set()
    for path in paths:
        for row in core.records(path, "id subject a b action"):
            wid = row["id"]
            if (not wid or wid in seen or row["subject"] not in SUBJECTS.values()
                    or any(row[col] not in RATINGS for col in ("a", "b"))):
                raise ValueError(f"Invalid or repeated audit ID {wid} in {path}")
            seen.add(wid)
    return seen


def script_warnings(changes):
    """Queue likely wrong-language values. JIS coverage alone cannot establish language."""
    for wid, row in changes.items():
        text = row["ja"]
        if not text or re.search(r"[ぁ-ヺ]", text):
            continue
        jis = text.encode("iso2022_jp", errors="ignore").decode("iso2022_jp")
        uncommon = sorted(set(re.findall(r"[一-鿿]", text)) - set(jis))
        if len(uncommon) >= 2:
            yield wid, "".join(uncommon), text


def draw(db, sources, changes, limit=PER_GROUP, corrections=(), *, exclude=frozenset()):
    if limit <= 0:
        raise ValueError("Invalid sample size")
    eligible = ((group, wid) for group, wid in admitted(sources, changes) if wid not in exclude)
    population, selected = choose(eligible, limit, seed=SEED)
    if not selected or len(selected) != sum(min(n, limit) for n in population.values()):
        raise ValueError("Empty sample or duplicate blind ID")
    notes = {entry["id"]: entry for entry in corrections}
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
        source = wid.partition(":")[0]
        if wid in notes:
            note = notes[wid]
            index = core.GLOSSES[source][1]
            if original[index] != note["after"]:
                raise ValueError("Stale corrected gloss " + wid)
            original[index] = note["before"]
            core.check_correction(change, tuple(original), note)
        core.check_values(change, tuple(original))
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
    parser.add_argument("--exclude", type=Path, action="append", default=[],
                        help="Prior P3 audit TSV to exclude from the sampling frame. Repeatable.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--score", nargs=2, type=Path, metavar=("A", "B"))
    mode.add_argument("--check-scripts", action="store_true",
                      help="List Japanese fields without kana containing multiple non-JIS kanji")
    args = parser.parse_args()
    changes = {row["id"]: row for row in core.completions()}
    if args.check_scripts:
        for warning in script_warnings(changes):
            print(*warning, sep="\t")
        return
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        core.inventory(db)
        corrections = core.records(core.CORRECTIONS, core.CORRECTION_HEADER)
        pop, sample, cards = draw(db, core.records(core.SOURCES, "id evidence"), changes, args.limit,
                                  corrections, exclude=exclusions(args.exclude))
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
