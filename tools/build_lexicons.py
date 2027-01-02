"""Build and verify a single offline trilingual pack. Network is opt-in."""
import argparse
import csv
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
from jitendex import enrich
from wikidata_names import add_names
from trilingual import integrate, local_hashes
from wiki_lexicon import wiktionary
from verify_concepts import report

LOCK = ROOT / "data/sources.lock.json"
SOURCE = ROOT / "build/sources"
OUTPUT = ROOT / "build/lexicon"
ASSETS = OUTPUT / "assets"
PACKS = {
    "cedict": (cedict, ["cedict.gz"]),
    "jmdict": (jmdict, ["JMdict_e.gz", "jitendex-en.zip", "jitendex-zh.zip", "jitendex-review.csv"]),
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
            "User-Agent": "SanYuDictionary/0.8 (+https://github.com/Hmiku-suki/my-dict)"})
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
        for language in ("zh", "ja", "en"):
            name = "enwiktionary-en.gz" if language == "en" else language + "wiktionary.gz"
            if sources[name]["sha256"] != json.loads(LOCK.read_text(encoding="utf-8"))[name]["sha256"]:
                sources[name]["version"] = "REVIEW dump and extraction dates on Kaikki rawdata.html"
        save_json(folder / LOCK.name, sources)


def header(folder):
    with gzip.open(folder / "cedict.gz", "rt", encoding="utf-8") as file:
        for line in file:
            if not line.startswith("#"):
                break
            yield line


def build_one(folder, sources, name, heads, proposals):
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
            if name == "jmdict":
                extra, pending = enrich(folder, db, proposals)
                stats.update(extra)
                pending = add_names(db, pending, stats)
                with (OUTPUT / "jm-pending.tsv").open("w", encoding="utf-8", newline="") as file:
                    writer = csv.writer(file, delimiter="\t", lineterminator="\n")
                    writer.writerow(["id", "ja", "en", "reason"])
                    writer.writerows(pending)
        stats["keys"] = db.execute("SELECT count(DISTINCT term) FROM lookup").fetchone()[0]
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError(f"{name} staging failed")
    print(name, dict(stats), flush=True)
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
    with ZipFile(folder / "jitendex-zh.zip") as zh:
        attribution = json.loads(zh.read("index.json"))["attribution"]
    (licenses / "sources.txt").write_text(f"""三语词典 · 数据来源与许可

自编示例由本项目提供。以下第三方数据分别适用原许可，项目代码的 MIT 许可不覆盖这些数据。离线总库 trilingual.syd 按原义项保留编号。用英文查到的双语词卡可能来自整条英文释义的反向匹配。词网展示同一概念的候选词，具体用法请结合释义判断。

CC-CEDICT · {sources['cedict.gz']['version']}
CC-CEDICT 社区贡献，MDBG 发布。保留简繁、数字拼音和英文释义，增加拼音及反查索引，分块压缩。改编数据（cc） 以 CC BY-SA 4.0 分发。
https://www.mdbg.net/chinese/dictionary?page=cedict

JMdict · {sources['JMdict_e.gz']['version']}
This application uses the Japanese and English components of the JMdict dictionary files. Copyright © James William BREEN and the Electronic Dictionary Research and Development Group. Used in conformance with the Group's licence.
按义项、写法及读音限制整理，选取词性和用法标记，添加索引并压缩。改编数据（jm） 以 CC BY-SA 4.0 分发。
{sources['jmproject.html']['url']}
{sources['edrdg.html']['url']}

Jitendex for Yomitan · {sources['jitendex-en.zip']['version']} · https://jitendex.org/
Jitendex-Yomitan 中文版 · greyindex · {sources['jitendex-zh.zip']['version']}
https://github.com/greyindex/jitendex-yomitan-zh
{attribution}
中文增补使用社区模型翻译和模型复核的释义，可能有误。初筛排除存疑编号，二次核对仅采纳未被标为存疑的完整义项，未定位的争议仍整条隔离，对照英文全义项、日文写法及读音，筛选、去重，另有项目补译。只抽取释义，不使用例句。jm 的改编数据以 CC BY-SA 4.0 分发。

Wikidata · https://www.wikidata.org/ · CC0 1.0 · https://creativecommons.org/publicdomain/zero/1.0/
Wikidata 贡献者提供部分专名。按同一实体的日文和英文名称核对中文标签，实体编号和快照见项目 data/wikidata-names.tsv。仅使用结构化标签。
名称对照（wd）由 Wikidata 贡献者提供，按同一实体编号匹配三种语言的标签，CC0 1.0。
https://huggingface.co/datasets/permutans/wikidata-labels · 20260928
补译（whole-links）沿用下列词典及维基词典许可，改编以 CC BY-SA 4.0 分发。机器辅助核对，可能有误。
来源快照及核对方法见 https://github.com/Hmiku-suki/my-dict/blob/main/docs/whole-coverage.md
部分中英、中日、日英双语记录的两个完整词项同时匹配同一条日英中记录时，补入唯一的第三语种候选。此类改编沿用 CC BY-SA 4.0。

固定原库补译（core-completions）· 项目编写及下列来源的改编 · CC BY-SA 4.0
中、英、日文维基词典贡献者、原词典及 EJDict（kujirahand，https://github.com/kujirahand/EJDict）。
义项与维基修订号见 https://github.com/Hmiku-suki/my-dict/blob/main/docs/fixed-core.md
参考补译经机器辅助匹配，仍可能有误。

原义校订及术语核对 · https://github.com/Hmiku-suki/my-dict/blob/main/docs/terms.md
部分计量单位参考 Unicode CLDR 47（Unicode-3.0，许可全文附后）。
核对资料包括 Human Phenotype Ontology（https://hpo.jax.org/）、JOGMEC 石油・天然ガス用語辞典，以及各语种维基百科与维基词典。项目独立编写释义，未打包术语库或翻译模型。

P3 义项核对 · https://github.com/Hmiku-suki/my-dict/blob/main/docs/p3.md
日本法務省「法令用語日英標準対訳辞書」第19版を参照し、本プロジェクトで編集。法令の翻訳は参考資料です。
https://www.japaneselawtranslation.go.jp/en/dicts/download
https://www.japaneselawtranslation.go.jp/en/index/terms
IMA–CNMNC（矿物名录 CC BY-SA 3.0）、日本天文学会、CIAAW、KEGG、MDN Web Docs contributors、NIST、维基百科贡献者、Wikidata 贡献者、NCBI Taxonomy、NLM RxNorm。版本和链接见项目核对记录。
This product uses publicly available data from the U.S. National Library of Medicine (NLM), National Institutes of Health, Department of Health and Human Services; NLM is not responsible for the product and does not endorse or recommend this or any other product.

原有词条的鸟类名称 · IOC World Bird List v15.2 · Gill F, D Donsker & P Rasmussen (Eds)
https://www.worldbirdnames.org/new/ioc-lists/master-list-2/ · Multilingual list
https://creativecommons.org/licenses/by/3.0/ · 按学名和常用名匹配，节选日文名，原名录另列各语言贡献者。

三语增补 · CC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0/
英文维基词典贡献者 {sources['enwiktionary-en.gz']['version']} · Kaikki.org / Wiktextract
https://en.wiktionary.org/wiki/ · https://kaikki.org/dictionary/English/
日文维基百科贡献者 {sources['jawiki-20261201-page.sql.gz']['version']} · Wikimedia Dumps
https://ja.wikipedia.org/wiki/ · https://dumps.wikimedia.org/jawiki/20261201/
按同一义项的中日翻译表、跨语言标题及直接重定向核对。仅取匹配词语，部分转为简体。以原词头访问对应页面及编辑历史。译名、同义词和名称直译可能有误。新增对译以 CC BY-SA 4.0 分发，原许可与免责声明保留。
中文维基百科贡献者 · Wikimedia Dumps 20261201 · https://zh.wikipedia.org/wiki/ · https://dumps.wikimedia.org/zhwiki/20261201/
增补使用中文标题、重定向和跨语言链接，部分转为简体。实体编号见 data/jm-zh-v09.tsv。项目另有模型补译，非人工审定，专有名称可能为直译或暂译。
https://github.com/Hmiku-suki/my-dict/blob/main/docs/v0.9.md

v1.0 · 校订及补译、术语对照、三语用法卡 · CC BY-SA 4.0
英文维基词典贡献者，Kaikki.org / Wiktextract 中文及日文词条，按义项进行交叉匹配，补入缺少的短译。保留源词头与可追溯编号。
https://kaikki.org/dictionary/Chinese/ · https://kaikki.org/dictionary/Japanese/
we: 行号与分组指向上述英文维基词典翻译表。同一义项仅保留单一中日对译的记录。
术语使用日、中、英维基百科贡献者提供的页面标题及日文跨语言链接（20261201），筛选、转换简繁、三语对照。Wikidata 实体标识按 CC0 提供。
https://ja.wikipedia.org/wiki/ · https://zh.wikipedia.org/wiki/ · https://en.wikipedia.org/wiki/
term:Q 编号可在 https://www.wikidata.org/wiki/ 后加 Q 编号查询各语言原页和贡献历史。
项目自编表达、补译含模型辅助筛选和复核。审校依据、来源行号及改动记录见 https://github.com/Hmiku-suki/my-dict/blob/main/docs/v1.0.md

检索补译和日常用语 · CC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0/
除上述来源外，另检索维基词典德、法、西、俄、韩文版贡献者提供的翻译表（2026 年 12 月），由 Kaikki.org / Wiktextract 提取。
https://de.wiktionary.org/ · https://fr.wiktionary.org/ · https://es.wiktionary.org/ · https://ru.wiktionary.org/ · https://ko.wiktionary.org/
按同一义项的词形、译名和语境筛选，部分转为简体。新增人名取自跨语标题中的音译，词条和短句经模型辅助复核及改写。
词头、来源行号及编辑历史查询方式见 https://github.com/Hmiku-suki/my-dict/blob/main/docs/search-coverage.md

中日直接对译 · expr:d 为下述中日维基词典翻译表选录，补写英文、注音和用法，expr:p 为项目自编。来源行号见 data/direct-phrases.tsv，均按 CC BY-SA 4.0 发布。
维基词典 · wzz / wjj / wjz / wzj / wze / wje / wtz / wtj
中文维基词典贡献者 {sources['zhwiktionary.gz']['version']}
日文维基词典贡献者 {sources['jawiktionary.gz']['version']}
https://zh.wiktionary.org/wiki/
https://ja.wiktionary.org/wiki/
展开全部可打开对应原词条及其编辑历史。部分三语词条来自同一页面同一义项的翻译表。按上面的地址加上原词头也可访问。释义按源页面语言显示，保留部分词性、用法标记和异体写法，过滤例句、音频、图片、重复及缺少释义的条目，编制离线索引并压缩。用独立词头核对单条中日短释义后增加反查索引，反查仅提供原方向释义作为候选。原贡献者保留版权，改编词包按 CC BY-SA 4.0 提供，不作担保。
数据由 Kaikki.org 提供，来自原始 Wiktextract 导出。Tatu Ylonen (2022), Wiktextract: Wiktionary as Machine-Readable Structured Data.
https://kaikki.org/zhwiktionary/rawdata.html
https://kaikki.org/jawiktionary/rawdata.html
https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use

以上改编数据均可按 CC BY-SA 4.0 复制、修改和再分发。请保留原署名、许可、改动说明和免责声明，后续改编沿用相同或兼容许可。未加密的词包、许可证和来源清单可从 APK 的 assets 目录解包取得。
https://creativecommons.org/licenses/by-sa/4.0/

WordNet · wn / pick / cow / wnja
Princeton WordNet 3.0
https://wordnet.princeton.edu/license-and-commercial-use
Chinese Open Wordnet 1.1 · Shan Wang and Francis Bond (2013), Building the Chinese Open Wordnet (COW): Starting from Core Synsets.
https://bond-lab.github.io/cow/
Japanese WordNet 2.1 · Hitoshi Isahara, Francis Bond, Kiyotaka Uchimoto, Masao Utiyama and Kyoko Kanzaki (2008), Development of Japanese WordNet.
https://bond-lab.github.io/wnja/
优选卡是从同一概念中选取的三语词头，经过机器交叉检查，尚未经过双人审校。选取词头、部分读法、英语不规则词形和释义，按概念编号与词性核对，编制索引、压缩。本包保留三份原许可和免责声明。各来源均未为本应用背书。

CC-CEDICT 原始文件头
{''.join(header(folder))}

{(ROOT / "data/evidence/Unicode-3.0.txt").read_text(encoding="utf-8")}""", encoding="utf-8")


def build(folder, sources):
    for name, info in sources.items():
        if info.get("version", "").startswith("REVIEW") or digest(folder / name) != info["sha256"]:
            raise ValueError(f"Unreviewed source: {name}")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        assets = Path(temp)
        notices(folder, sources, assets)
        inputs = local_hashes()
        heads = defaultdict(set)
        proposals = {}
        stats = {name: build_one(folder, sources, name, heads, proposals) for name in PACKS}
        stats["wordnet"]["dual_evidence"] = report(OUTPUT)
        expected = next(int(line.split("=")[1]) for line in header(folder) if line.startswith("#! entries="))
        if expected != stats["cedict"]["entries"]:
            raise ValueError("CC-CEDICT count differs from header")
        stats["headword_forms"] = {lang: len(words) for lang, words in heads.items()}
        stats["trilingual"] = integrate(OUTPUT, assets, folder, proposals, sources)
        if inputs != local_hashes():
            raise ValueError("Local inputs changed during build")
        print("trilingual", stats["trilingual"])
        hashes = {p.relative_to(assets).as_posix(): digest(p) for p in sorted(assets.rglob("*")) if p.is_file()}
        save_json(assets / "manifest.json", {"sources": sources, "local": local_hashes(),
                                             "stats": stats, "sha256": hashes})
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
