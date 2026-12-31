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


def tables(folder):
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
            with (BUILD / f"v05-{lang}-review.tsv").open(encoding="utf-8") as source, (
                    folder / f"queries-{lang}.tsv").open("w", encoding="utf-8-sig", newline="") as out:
                writer = csv.writer(out, delimiter="\t")
                writer.writerow(["查询", "命中类型", "第1条", "第2条", "第3条", "首个正确排名", "错误对译", "有效三语", "备注", "来源编号"])
                for row in csv.DictReader(source, delimiter="\t"):
                    ids = row["top3_ids"]
                    cards = [card(wid) for wid in ids.split(",") if wid]
                    writer.writerow([row["query"], row["match"], *cards, *([""] * (3 - len(cards))),
                                     "", "", "", "", ids])
        with (OUTPUT / "concept-review.tsv").open(encoding="utf-8") as source, (
                folder / "concepts.tsv").open("w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out, delimiter="\t")
            writer.writerow(["编号", "中文", "日文", "英文", "英文定义", "中译日证据", "日译中证据",
                             "结论", "备注", "中译日编号", "日译中编号"])
            for row in csv.DictReader(source, delimiter="\t"):
                evidence = [row["zh-ja"], row["ja-zh"]]
                writer.writerow([*[clean(row[key]) for key in ("synset", "zh", "ja", "en", "definition")],
                                 *[card(key) if key else "" for key in evidence], "", "", *evidence])


def regressions(folder):
    with (folder / "regressions.tsv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter="\t")
        writer.writerow(["语种", "查询", "提示词", "旧版前三来源", "新版前三来源", "复核原因"])
        for lang in LABEL:
            def results(version):
                with (BUILD / f"{version}-{lang}-review.tsv").open(encoding="utf-8") as file:
                    return {r["query"]: r for r in csv.DictReader(file, delimiter="\t")}
            old, new = results("v04"), results("v05")
            if set(old) != set(new):
                raise ValueError("Comparison needs identical queries")
            for word, row in old.items():
                if row["top3_signal"] == "true" and new[word]["top3_signal"] == "false":
                    writer.writerow([LABEL[lang], word, row["target"], row["top3_ids"],
                                     new[word]["top3_ids"], "pending"])


def main():
    folder = BUILD / "review"
    folder.mkdir(exist_ok=True)
    tables(folder)
    regressions(folder)
    with ZipFile(BUILD / "review.zip", "w", compression=ZIP_DEFLATED) as bundle:
        for name in ("concepts", "regressions", "queries-zh", "queries-en", "queries-ja"):
            bundle.write(folder / (name + ".tsv"), name + ".tsv")
        for src in sorted((ASSETS / "licenses").iterdir()):
            bundle.write(src, "licenses/" + src.name)
        bundle.write(ASSETS / "manifest.json", "manifest.json")
        bundle.write(ROOT / "data/eval/README.md", "eval-license.md")
        bundle.write(ROOT / "docs/quality.md", "README.md")
        bundle.write(ROOT / "tools/score_reviews.py", "score_reviews.py")
        bundle.write(ROOT / "data/eval/zh-ja.tsv", "metrics/zh-ja-targets.tsv")
        for lang in LABEL:
            bundle.write(BUILD / f"v05-{lang}-review.tsv", f"metrics/{lang}.tsv")


if __name__ == "__main__":
    main()
