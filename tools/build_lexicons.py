"""Build and verify the four independent third-party packs. Network is opt-in."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import gzip
import json
from pathlib import Path
import shutil
import sqlite3
import tarfile
from tempfile import TemporaryDirectory
import urllib.request
from zipfile import ZipFile

from build_dictionary import ROOT, create_tables, digest
from import_lexicons import cedict, jmdict, member, wordnet, indexed
from pack import pack
from verify_pack import verify
from wiki_lexicon import wiktionary
from verify_concepts import report

LOCK = ROOT / "data/sources.lock.json"
SOURCE = ROOT / "build/sources"
OUTPUT = ROOT / "build/lexicon"
ASSETS = OUTPUT / "assets"
PACKS = {
    "cedict": (cedict, ["cedict.gz"]),
    "jmdict": (jmdict, ["JMdict_e.gz"]),
    "wiktionary": (wiktionary, ["zhwiktionary.gz", "jawiktionary.gz"]),
    "wordnet": (wordnet, ["pwn.tar.gz", "cow.tar.xz", "wnja.tar.xz"]),
}


def save_json(path, content):
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fetch(folder, sources, review):
    folder.mkdir(parents=True, exist_ok=True)
    for name, info in sources.items():
        path = folder / name
        if not review and path.exists() and digest(path) == info["sha256"]:
            continue
        temp = folder / (name + ".part")
        request = urllib.request.Request(info["url"], headers={
            "User-Agent": "SanYuDictionary/0.6 (+https://github.com/Hmiku-suki/my-dict)"})
        with urllib.request.urlopen(request, timeout=120) as stream, temp.open("wb") as file:
            shutil.copyfileobj(stream, file)
        actual = digest(temp)
        if actual != info["sha256"] and not review:
            raise ValueError(f"{name} changed. Review the new release with --candidate first.")
        print(name, "unchanged" if actual == info["sha256"] else "CHANGED", actual)
        temp.replace(path)
        info["sha256"] = actual
    if review:
        sources["cedict.gz"]["version"] = next(
            line.strip().split("=", 1)[1] for line in header(folder) if line.startswith("#! date="))
        with gzip.open(folder / "JMdict_e.gz", "rt", encoding="utf-8") as file:
            date = next(line for line in file if line.startswith("<!-- JMdict created: "))
            sources["JMdict_e.gz"]["version"] = date.split()[3]
        for language in ("zh", "ja"):
            name = language + "wiktionary.gz"
            if sources[name]["sha256"] != json.loads(LOCK.read_text(encoding="utf-8"))[name]["sha256"]:
                sources[name]["version"] = "REVIEW dump and extraction dates on Kaikki rawdata.html"
        save_json(folder / LOCK.name, sources)


def header(folder):
    with gzip.open(folder / "cedict.gz", "rt", encoding="utf-8") as file:
        for line in file:
            if not line.startswith("#"):
                break
            yield line


def build_one(folder, sources, name, assets, heads):
    parser, files = PACKS[name]
    db_path = OUTPUT / (name + ".db")
    db_path.unlink(missing_ok=True)
    stats = Counter()
    with closing(sqlite3.connect(db_path)) as db:
        create_tables(db)
        db.execute("PRAGMA cache_size = -65536")
        with db:
            db.executemany("INSERT INTO metadata VALUES(?,?)",
                           [(file, json.dumps(sources[file], sort_keys=True)) for file in files])
            if name == "wordnet":
                db.execute("INSERT INTO metadata VALUES(?,?)", ("concepts", digest(ROOT / "data/concepts.tsv")))
            for record, terms in parser(folder, stats, heads):
                keys = indexed(terms)
                if not keys or any("\0" in field for field in record):
                    raise ValueError(f"Invalid record {record[0]}")
                stats["records"] += 1
                number = stats["records"]
                db.execute("INSERT INTO senses VALUES(?,?,?,?,?,?,?,?,?)", (number, *record))
                db.executemany("INSERT INTO lookup VALUES(?,?)", [(k, number) for k in keys])
                stats["postings"] += len(keys)
        stats["keys"] = db.execute("SELECT count(DISTINCT term) FROM lookup").fetchone()[0]
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError(f"{name} staging failed")
    print(name, dict(stats), flush=True)
    path = assets / (name + ".syd")
    pack(db_path, path)
    verify(db_path, path)
    stats["bytes"] = path.stat().st_size
    return dict(stats)


def notices(folder, sources, assets):
    licenses = assets / "licenses"
    licenses.mkdir()
    for file in ("cc.txt", "edrdg.html", "jmproject.html"):
        shutil.copyfile(folder / file, licenses / file)
    for name, path in (("pwn.tar.gz", "WordNet-3.0/LICENSE"),
                       ("cow.tar.xz", "cow/LICENSE"), ("wnja.tar.xz", "wnja/LICENSE")):
        with tarfile.open(folder / name) as archive:
            (licenses / (name.split(".")[0] + ".txt")).write_bytes(member(archive, path).read())
    (licenses / "sources.txt").write_text(f"""三语词典 · 数据来源与许可

自编示例由本项目提供。以下第三方数据分别适用原许可，项目代码的 MIT 许可不覆盖这些数据。每张词卡标有来源。用英文查到的双语词卡可能来自整条英文释义的反向匹配。词网展示同一概念的候选词，具体用法请结合释义判断。

CC-CEDICT · {sources['cedict.gz']['version']}
CC-CEDICT 社区贡献，MDBG 发布。保留简繁、数字拼音和英文释义，增加拼音及反查索引，分块压缩。改编词包 cedict.syd 以 CC BY-SA 4.0 分发。
https://www.mdbg.net/chinese/dictionary?page=cedict

JMdict · {sources['JMdict_e.gz']['version']}
This application uses the Japanese and English components of the JMdict dictionary files. Copyright © James William BREEN and the Electronic Dictionary Research and Development Group. Used in conformance with the Group's licence.
按义项、写法及读音限制整理，选取词性和用法标记，添加索引并压缩。改编词包 jmdict.syd 以 CC BY-SA 4.0 分发。
{sources['jmproject.html']['url']}
{sources['edrdg.html']['url']}

维基词典 · wiktionary.syd
中文维基词典贡献者 {sources['zhwiktionary.gz']['version']}
日文维基词典贡献者 {sources['jawiktionary.gz']['version']}
https://zh.wiktionary.org/wiki/
https://ja.wiktionary.org/wiki/
每张维基词典词卡可打开对应原词条及其编辑历史。按上面的地址加上原词头也可访问。释义按源页面语言显示，保留部分词性、用法标记和异体写法，过滤例句、音频、图片、重复及缺少释义的条目，编制离线索引并压缩。用独立词头核对单条中日短释义后增加反查索引，反查仅提供原方向释义作为候选，未借用其他词典的译文。原贡献者保留版权，改编词包按 CC BY-SA 4.0 提供，不作担保。
数据由 Kaikki.org 提供，来自原始 Wiktextract 导出。Tatu Ylonen (2022), Wiktextract: Wiktionary as Machine-Readable Structured Data.
https://kaikki.org/zhwiktionary/rawdata.html
https://kaikki.org/jawiktionary/rawdata.html
https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use

以上三份改编数据均可按 CC BY-SA 4.0 复制、修改和再分发。请保留原署名、许可、改动说明和免责声明，后续改编沿用相同或兼容许可。未加密的词包、许可证和来源清单可从 APK 的 assets 目录解包取得。
https://creativecommons.org/licenses/by-sa/4.0/

WordNet · wordnet.syd
Princeton WordNet 3.0
https://wordnet.princeton.edu/license-and-commercial-use
Chinese Open Wordnet 1.1 · Shan Wang and Francis Bond (2013), Building the Chinese Open Wordnet (COW): Starting from Core Synsets.
https://bond-lab.github.io/cow/
Japanese WordNet 2.1 · Hitoshi Isahara, Francis Bond, Kiyotaka Uchimoto, Masao Utiyama and Kyoko Kanzaki (2008), Development of Japanese WordNet.
https://bond-lab.github.io/wnja/
优选卡是从同一概念中选取的三语词头，经过机器交叉检查，尚未经过双人审校。选取词头、部分读法、英语不规则词形和释义，按概念编号与词性核对，编制索引、压缩。本包保留三份原许可和免责声明。各来源均未为本应用背书。

CC-CEDICT 原始文件头
{''.join(header(folder))}""", encoding="utf-8")


def build(folder, sources):
    for name, info in sources.items():
        if info.get("version", "").startswith("REVIEW") or digest(folder / name) != info["sha256"]:
            raise ValueError(f"Unreviewed source: {name}")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        assets = Path(temp)
        notices(folder, sources, assets)
        heads = defaultdict(set)
        stats = {name: build_one(folder, sources, name, assets, heads) for name in PACKS}
        stats["wordnet"]["dual_evidence"] = report(OUTPUT)
        expected = next(int(line.split("=")[1]) for line in header(folder) if line.startswith("#! entries="))
        if expected != stats["cedict"]["entries"]:
            raise ValueError("CC-CEDICT count differs from header")
        stats["headword_forms"] = {lang: len(words) for lang, words in heads.items()}
        print(stats["headword_forms"])
        hashes = {p.relative_to(assets).as_posix(): digest(p) for p in sorted(assets.rglob("*")) if p.is_file()}
        save_json(assets / "manifest.json", {"sources": sources, "stats": stats, "sha256": hashes})
        # Never expose a partial generation to a Gradle build.
        if ASSETS.exists():
            shutil.rmtree(ASSETS)
        assets.replace(ASSETS)
    with ZipFile(OUTPUT / "lexicon.zip", "w") as bundle:
        for path in sorted(ASSETS.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(OUTPUT))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--fetch", action="store_true", help="download locked sources and build")
    action.add_argument("--candidate", action="store_true", help="stage latest upstreams for review only")
    cli.add_argument("--source", type=Path, default=SOURCE, help="directory of reviewed inputs")
    args = cli.parse_args()
    locked = json.loads(LOCK.read_text(encoding="utf-8"))
    if args.candidate:
        fetch(ROOT / "build/candidate", locked, True)
    else:
        if args.fetch:
            fetch(args.source, locked, False)
        build(args.source, locked)
