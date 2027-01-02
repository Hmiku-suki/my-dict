"""Measure complete cards on real Android search results. This does not grade the translation."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

from build_dictionary import ROOT, digest
from eval_queries import sample, SOURCES
from search_links import RECHECK, records

HASHES = {
    "zh": "25599e00347b893e55c3058a748819b3fe19403291cd12f7c03af128e7f3fe45",
    "en": "5351ff405b1126ef555791dd4d9798a48e3e9a501a9fc481a9da957752cfb458",
    "ja": "6f734851c4881295d66947e09987ccb17010bb71cd9df7b6e326870c847508d6",
}


def backlog():
    return records(RECHECK, "id head field candidate method source left right")


def decisions():
    additions = {(r["id"], r["field"]): r["value"] for r in records()}
    totals = Counter()
    for row in backlog():
        current = additions.get((row["id"], row["field"]))
        totals["held" if current is None else "confirmed" if current == row["candidate"] else "revised"] += 1
    return dict(totals)


def export(path):
    """Human-readable decisions, including the candidates which stayed out of the pack."""
    labels = {"zh": "中文", "en": "英文", "ja": "日文"}
    links = {(r["id"], r["field"]): r for r in records()}
    with path.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(["词头", "义项编号", "待补语言", "旧候选", "复核结论", "采用译文", "采用依据", "复核说明",
                         "原候选依据", "另一语言检索一", "另一语言检索二"])
        for r in backlog():
            linked = links.get((r["id"], r["field"]), {})
            current = linked.get("value", "")
            verdict = "暂缓" if not linked else "保留" if current == r["candidate"] else "修订"
            values = [r["head"], r["id"], labels[r["field"]], r["candidate"], verdict, current,
                      linked.get("evidence", ""), linked.get("note", ""), r["source"], r["left"], r["right"]]
            writer.writerow(["'" + x if x.startswith(("=", "+", "-", "@")) else x for x in values])


def queries(path):
    with path.open("w", encoding="utf-8") as dest:
        for lang, name in SOURCES.items():
            src = ROOT / "build/sources" / name
            if digest(src) != HASHES[lang]:
                raise ValueError("Frequency source has changed: " + name)
            terms = list(sample(lang, src, 10000))
            if len(terms) != 10000:
                raise ValueError("Short frequency sample")
            for word in terms:
                print(lang, word, sep="\t", file=dest)
        for word in dict.fromkeys(row["head"] for row in backlog()):
            print("review", word, sep="\t", file=dest)


def results(path, first=None):
    samples = {}
    with path.open(encoding="utf-8") as stream:
        for r in csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE):
            key = r["set"], r["query"]
            if (key in samples or r["complete"] not in ("true", "false") or
                    r["match"] not in ("miss", "comparison", "exact", "derived") or
                    r["match"] == "miss" and r["complete"] == "true"):
                raise ValueError("Bad or duplicate result " + str(key))
            if first is not None:
                first[key] = r["ids"].partition(",")[0] if r["match"] != "miss" else ""
            samples[key] = "miss" if r["match"] == "miss" else "full" if r["complete"] == "true" else "partial"
    return samples


def compare(before, after):
    if not before or before.keys() != after.keys():
        raise ValueError("Different query sets")
    stats = defaultdict(Counter)
    for key, old in before.items():
        now = after[key]
        row = stats[key[0]]
        row["total"] += 1
        row[now] += 1
        if old == "full":
            row["original"] += 1
        if old != now:
            row[old + "->" + now] += 1
    return stats


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group(required=True)
    options.add_argument("--queries", type=Path)
    options.add_argument("--report", type=Path)
    options.add_argument("--compare", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    args = cli.parse_args()
    print("Review decisions", decisions())
    if args.report:
        export(args.report)
    elif args.queries:
        queries(args.queries)
    else:
        previous, current = {}, {}
        changes = compare(results(args.compare[0], previous), results(args.compare[1], current))
        shadowed = [key for key, hit in previous.items()
                    if hit and not hit.startswith("wd:") and current[key].startswith("wd:")]
        if shadowed:
            raise SystemExit(f"{len(shadowed)} queries replaced by names. Inspect {shadowed[:10]}")
        for name, counts in changes.items():
            print(name, dict(counts))
        if any(c["full->partial"] or c["full->miss"] or c["partial->miss"] for c in changes.values()):
            raise SystemExit("Lost results. Inspect both TSVs before shipping.")
