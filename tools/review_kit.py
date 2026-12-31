"""Bundle visible results, evidence, provenance and empty independent review fields."""
import csv
from contextlib import ExitStack, closing
import sqlite3
from zipfile import ZIP_DEFLATED, ZipFile

from build_dictionary import ROOT, FIELDS, entries
from build_lexicons import ASSETS, OUTPUT, PACKS
from build_phrases import expressions

BUILD = ROOT / "build"
LABEL = {"zh": "中", "en": "英", "ja": "日"}


def clean(text):
    value = " ".join(text.split())
    return "'" + value if value.startswith(("=", "+", "-", "@")) else value


def tables(folder, version):
    with ExitStack() as stack:
        dbs = {name: stack.enter_context(closing(sqlite3.connect(
            (OUTPUT / (name + ".db")).as_uri() + "?mode=ro", uri=True))) for name in PACKS}
        local = {item["id"]: tuple(item[field] for field in FIELDS) for item in entries()}
        local.update({r[0]: r for r, _ in expressions()})

        def card(wid):
            record = local.get(wid)
            if record is None:
                prefix = wid.split(":")[0]
                source = {"jm": "jmdict", "cc": "cedict"}.get(
                    prefix, "wiktionary" if prefix in ("wzz", "wjz", "wzj", "wjj", "wze", "wje") else "wordnet")
                record = dbs[source].execute("SELECT id,label,zh,pinyin,en,ipa,ja,kana FROM senses WHERE id=?",
                                             (wid,)).fetchone()
            _, label, zh, py, en, ipa, ja, kana = record
            return clean(" · ".join(s for s in (label, zh, py, en, ipa, ja, kana) if s))

        for lang in LABEL:
            with (BUILD / f"{version}-{lang}-review.tsv").open(encoding="utf-8") as source, (
                    folder / f"{'extra' if version == 'extra' else 'queries'}-{lang}.tsv").open("w", encoding="utf-8-sig", newline="") as out:
                writer = csv.writer(out, delimiter="\t")
                writer.writerow(["查询", "命中类型", "第1条", "第2条", "第3条", "首个正确排名", "错误对译", "有效三语", "备注", "来源编号"])
                for row in csv.DictReader(source, delimiter="\t"):
                    ids = row["top3_ids"]
                    reverse = row["reverse_ids"].split(",")
                    cards = [("整词反查候选 · " if wid in reverse else "") + card(wid)
                             for wid in ids.split(",") if wid]
                    writer.writerow([row["query"], row["match"], *cards, *([""] * (3 - len(cards))),
                                     "", "", "", "", ids])
        if version == "extra":
            return
        with (OUTPUT / "concept-review.tsv").open(encoding="utf-8") as source, (
                folder / "concepts.tsv").open("w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out, delimiter="\t")
            writer.writerow(["编号", "中文", "日文", "英文", "英文定义", "中译日证据", "日译中证据",
                             "结论", "备注", "中译日编号", "日译中编号"])
            for row in csv.DictReader(source, delimiter="\t"):
                evidence = [row["zh-ja"], row["ja-zh"]]
                writer.writerow([*[clean(row[key]) for key in ("synset", "zh", "ja", "en", "definition")],
                                 *[card(key) if key else "" for key in evidence], "", "", *evidence])


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def regressions(folder):
    data = ROOT / "data/eval"
    baseline = {(r["lang"], r["query"]): r for r in rows(data / "baseline-v05.tsv")}
    current = {(l, r["query"]): r for l in LABEL for r in rows(BUILD / f"v06-{l}-review.tsv")}
    if len(current) != 3000 or baseline.keys() != current.keys():
        raise ValueError("Need the same 3,000 queries for both versions")
    cards = {l: {r["查询"]: r for r in rows(folder / f"queries-{l}.tsv")} for l in LABEL}
    fixed = rows(data / "regressions-v05.tsv")
    if len({(r["lang"], r["query"]) for r in fixed}) != 93:
        raise ValueError("Missing regression cases")
    failures = []
    with (folder / "regressions.tsv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter="\t")
        writer.writerow(["语种", "查询", "目标提示", "预期义项", "前三编号", "预期义项全部出现", "提示命中",
                         "第1条", "第2条", "第3条", "v0.4前三", "v0.5前三", "人工意见"])
        for r in fixed:
            lang, word = r["lang"], r["query"]
            prior, now = baseline[lang, word], current[lang, word]
            if prior["top3_ids"] != r["v05_ids"] or prior["top3_signal"] != "false":
                raise ValueError(f"Inconsistent v0.5 baseline for {lang} {word}")
            reached = set(r["expected"].split(",")) <= set(now["top3_ids"].split(","))
            if not reached or now["top3_signal"] != "true":
                failures.append(word)
            writer.writerow([LABEL[lang], word, now["target"], r["expected"], now["top3_ids"], reached,
                             now["top3_signal"], *[cards[lang][word][f"第{i}条"] for i in range(1, 4)],
                             r["v04_ids"], r["v05_ids"], ""])
    with (folder / "changes.tsv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter="\t")
        writer.writerow(["语种", "查询", "提示词", "v0.5命中", "v0.6命中", "v0.5前三", "v0.6前三"])
        for key, old in baseline.items():
            new = current[key]
            if old["target"] != new["target"]:
                raise ValueError(f"Changed cues for {key}")
            if old["top3_signal"] != new["top3_signal"]:
                writer.writerow([*key, new["target"], old["top3_signal"], new["top3_signal"],
                                 old["top3_ids"], new["top3_ids"]])
    if failures:
        raise ValueError(f"v0.5 regressions unresolved: {failures}")
    print(f"Verified {len(fixed)} queries against the expected sense IDs and original cues.")


def main():
    folder = BUILD / "review"
    folder.mkdir(exist_ok=True)
    tables(folder, "v06")
    tables(folder, "extra")
    regressions(folder)
    with ZipFile(BUILD / "review.zip", "w", compression=ZIP_DEFLATED) as bundle:
        for name in ("concepts", "regressions", "changes"):
            bundle.write(folder / (name + ".tsv"), name + ".tsv")
        for src in sorted((ASSETS / "licenses").iterdir()):
            bundle.write(src, "licenses/" + src.name)
        bundle.write(ASSETS / "manifest.json", "manifest.json")
        bundle.write(ROOT / "data/eval/README.md", "eval-license.md")
        bundle.write(ROOT / "docs/v0.6.md", "README.md")
        bundle.write(ROOT / "tools/score_reviews.py", "score_reviews.py")
        bundle.write(ROOT / "data/eval/zh-ja.tsv", "metrics/zh-ja-targets.tsv")
        bundle.write(ROOT / "data/eval/extra-before-v06.tsv", "metrics/extra-before-v06.tsv")
        for lang in LABEL:
            for prefix, version in (("queries", "v06"), ("extra", "extra")):
                name = f"{prefix}-{lang}.tsv"
                bundle.write(folder / name, name)
                bundle.write(BUILD / f"{version}-{lang}-review.tsv", f"metrics/{name}")


if __name__ == "__main__":
    main()
