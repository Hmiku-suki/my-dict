"""Sample meanings, independent of query fixtures, cues, hit order and lookup frequency."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from hashlib import sha256
import heapq
import json
from math import sqrt
from pathlib import Path
import sqlite3
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]

SEED = "sanyu-senses-10-published"
PER_GROUP = 60
HEADER = "盲号 日文 读音 英文 中文 用法 结论 说明".split()
RATINGS = {"", "正确", "错义", "不完整", "待定"}


def key(wid, seed=SEED):
    return sha256((seed + "\0" + wid).encode()).hexdigest()[:20]


def stratum(wid, method, multiple):
    if wid.startswith("wd:"):
        return "名称对照"
    if method == "core":
        return "固定原库补译"
    if method == "whole":
        return "全库补译"
    if wid.startswith("expr:"):
        return "表达及用法卡"
    if wid.startswith(("term:", "we:")):
        return "术语对照"
    if method == "search":
        return "检索复核"
    if method in ("fixed", "editor"):
        return "校订"
    if method == "joint":
        return "同条三语"
    if method == "triangle":
        return "双路交叉"
    if method == "reference":
        return "词形与参照"
    return "原库多义" if multiple else "原库其他"


def choose(records, limit=PER_GROUP, *, seed=SEED):
    """Priorities depend on stable IDs only. Retain the lowest hashes in each group."""
    population, chosen = Counter(), defaultdict(list)
    for group, wid in records:
        population[group] += 1
        bucket = chosen[group]
        heapq.heappush(bucket, (-int(key(wid, seed), 16), wid))
        if len(bucket) > limit:
            heapq.heappop(bucket)
    return population, {key(wid, seed): (g, wid) for g, rows in chosen.items() for _, wid in rows}


def draw(db):
    from review_kit import clean

    import lexical_v1
    import sense_fixes
    import search_links
    import whole_coverage
    import fixed_core

    methods = {r["id"]: r["method"] for r in lexical_v1.records()}
    methods.update(dict.fromkeys(sense_fixes.load(), "fixed"))
    methods.update((r["id"], "search") for r in search_links.records())
    methods.update((r["id"], "core") for r in fixed_core.completions())
    methods.update((r["id"], "whole") for r in search_links.records(whole_coverage.LINKS, whole_coverage.LINK_HEADER))
    for wid, zh, en, ja in db.execute("""SELECT id,zh,en,ja FROM senses
            WHERE label LIKE '% · 补译' AND (id GLOB 'w*:*' OR id GLOB 'cc:*')"""):
        if wid not in methods and (
                wid.startswith("wje:") and lexical_v1.reference(wid, "", en, ja) == zh or
                wid.startswith("cc:") and lexical_v1.reference(wid, zh, en, "") == ja or
                wid.startswith(("wzj:", "wjz:")) and lexical_v1.reference(wid, zh, "", ja) == en):
            methods[wid] = "reference"
    # A repeated Japanese spelling/reading with distinct English glosses is a risk
    # indicator. It does not by itself establish that two senses really differ.
    rows = db.execute("""WITH triples AS (
           SELECT id,ja,en FROM senses WHERE ja<>'' AND zh<>'' AND en<>''
         ), poly AS (SELECT ja FROM triples GROUP BY ja HAVING min(en)<>max(en))
         SELECT id,poly.ja IS NOT NULL FROM triples LEFT JOIN poly USING(ja)""")
    population, selected = choose((stratum(wid, methods.get(wid), multi), wid) for wid, multi in rows)
    if len(selected) != sum(min(v, PER_GROUP) for v in population.values()):
        raise ValueError("Duplicate blind ID")
    cards = {}
    for code, (group, wid) in selected.items():
        ja, kana, en, zh, label = db.execute(
            "SELECT ja,kana,en,zh,label FROM senses WHERE id=?", (wid,)).fetchone()
        usage = label.partition(" · ")[2].removesuffix(" · 补译")
        cards[code] = (code, *map(clean, (ja, kana, en, zh, usage)))
    return population, selected, cards


def export(folder, population, selected, cards, *, seed=SEED):
    folder.mkdir(exist_ok=True, parents=True)
    for role in ("A", "B"):
        with (folder / f"{role}.tsv").open("w", newline="", encoding="utf-8-sig") as stream:
            table = csv.writer(stream, delimiter="\t", lineterminator="\n")
            table.writerow(HEADER)
            for code in sorted(cards, key=lambda c: key(c, role)):
                table.writerow([*cards[code], "", ""])
    index = {"seed": seed, "population": population, "selected": selected, "cards": cards,
             "counts": Counter(g for g, _ in selected.values())}
    (folder / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def ratings(path, cards):
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, delimiter="\t")
        if next(rows, None) != HEADER:
            raise ValueError("Unexpected review header")
        for row in rows:
            if (len(row) != len(HEADER) or row[0] in result or tuple(row[:-2]) != cards.get(row[0])
                    or row[-2] not in RATINGS):
                raise ValueError(f"Invalid, duplicate or altered review: {row[:1]}")
            result[row[0]] = row[-2]
    if result.keys() != cards.keys():
        raise ValueError("Missing reviews")
    return result


def wilson(correct, n):
    z = 1.96
    rate = correct / n
    center = rate + z*z/(2*n)
    spread = z * sqrt((rate * (1-rate) + z*z/(4*n)) / n)
    return [(center + sign * spread) / (1 + z*z/n) for sign in (-1, 1)]


def score(population, selected, first, second, decisions=None):
    groups = defaultdict(Counter)
    disputes, pending = [], []
    for code, (group, _) in selected.items():
        a, b = first[code], second[code]
        vote = decisions[code] if decisions else ""
        contested = bool(a and b) and (a != b or a == "待定")
        if vote and not contested:
            raise ValueError("Can only adjudicate disputed ratings: " + code)
        if not a or not b:
            pending.append(code)
            outcome = "未评"
        elif contested and vote in ("", "待定"):
            disputes.append(code)
            outcome = "需仲裁"
        else:
            outcome = vote if contested else a
        groups[group][outcome] += 1
    weighted = 0
    report = {}
    for g, counts in groups.items():
        n = sum(counts.values())
        entry = dict(counts, population=population[g], sample=n)
        if not counts["需仲裁"] and not counts["未评"]:
            rate = counts["正确"] / n
            entry.update(accuracy=rate, wilson95=wilson(counts["正确"], n))
            weighted += population[g] * rate
        report[g] = entry
    result = dict(groups=report, pending=len(pending), adjudicate=sorted(disputes))
    if not pending and not disputes:
        result["weighted_accuracy"] = weighted / sum(population.values())
    return result


def read_index(path):
    # The standalone kit can score the original draw without access to the SQLite build.
    index = json.loads(path.read_text(encoding="utf-8"))
    population, selected = index["population"], index["selected"]
    cards = {k: tuple(v) for k, v in index["cards"].items()}
    counts = Counter(g for g, _ in selected.values())
    if (index["seed"] != SEED or not cards or cards.keys() != selected.keys() or
            counts != index["counts"] or counts.keys() != population.keys() or
            any(counts[g] > size for g, size in population.items()) or
            any(key(wid) != code or cards[code][0] != code for code, (_, wid) in selected.items())):
        raise ValueError("Invalid review index")
    return population, selected, cards


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "build/sense-review")
    cli.add_argument("--score", nargs=2, type=Path, metavar=("A", "B"))
    cli.add_argument("--adjudication", type=Path)
    cli.add_argument("--index", type=Path, help="score using the unmodified index.json from the review kit")
    args = cli.parse_args()
    if args.index:
        if not args.score:
            cli.error("Use --index with --score")
        population, selected, cards = read_index(args.index)
    else:
        from build_dictionary import digest
        from build_lexicons import OUTPUT

        meta = json.loads((OUTPUT / "assets/manifest.json").read_text(encoding="utf-8"))
        for name, value in meta["local"].items():
            if digest(ROOT / "data" / name) != value:
                cli.error("Rebuild dictionary for the current version")
        with closing(sqlite3.connect((OUTPUT / "trilingual.db").as_uri() + "?mode=ro", uri=True)) as db:
            population, selected, cards = draw(db)
        if sum(population.values()) != meta["stats"]["trilingual"]["complete"]:
            cli.error("Dictionary version mismatch")
    if args.score:
        paths = args.score + ([args.adjudication] if args.adjudication else [])
        if any(p.samefile(q) for i, p in enumerate(paths) for q in paths[:i]):
            cli.error("Reviewers must use separate files")
        report = score(population, selected, *(ratings(p, cards) for p in paths))
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if args.adjudication:
            cli.error("Use --adjudication with --score")
        if any((args.out / n).exists() for n in ("A.tsv", "B.tsv")):
            cli.error("Choose a new --out directory to preserve existing reviews")
        export(args.out, population, selected, cards)
        with ZipFile(args.out.with_suffix(".zip"), "w", compression=ZIP_DEFLATED) as bundle:
            for name in ("A.tsv", "B.tsv", "index.json"):
                bundle.write(args.out / name, name)
            bundle.write(Path(__file__), "sense_review.py")
            bundle.write(OUTPUT / "assets/manifest.json", "manifest.json")
            for path in (OUTPUT / "assets/licenses").iterdir():
                bundle.write(path, "licenses/" + path.name)
            bundle.write(ROOT / "docs/sense-review.md", "README.md")
        print(f"{len(cards)} sampled from {sum(population.values())} complete senses", population)


if __name__ == "__main__":
    main()
