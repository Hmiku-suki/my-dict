"""Replay frozen sense-level links. Never translate recursively or index a guessed word."""
from collections import Counter
import csv
import gzip
import re

from build_dictionary import ROOT
from supplement import fingerprint

PATH = ROOT / "data/links-v1.tsv.gz"
HEADER = "id fingerprint field value method evidence similarity".split()
LANG = {"zh": re.compile("[一-鿿]+"), "en": re.compile("[A-Za-z][a-zA-Z' -]+"),
        "ja": re.compile("[一-鿿ぁ-ヺ々ー・]+")}
METHODS = {"joint", "triangle", "editor"}
FORMS = {
    "複数形": "复数形式", "過去形・過去分詞": "过去式和过去分词", "過去形・過去分詞形": "过去式和过去分词",
    "直説法現在第三人称単数形": "直陈式一般现在时第三人称单数", "現在分詞": "现在分词",
    "動名詞又は現在分詞": "动名词或现在分词", "三人称単数現在形": "第三人称单数现在式",
    "現在第三人称単数形": "第三人称单数现在式", "動名詞形又は現在分詞形": "动名词或现在分词",
    "異綴": "另一种拼写", "比較級": "比较级", "最上級": "最高级", "異形": "变体",
    "異表記": "另一种写法", "頭字語": "首字母缩略语", "旧綴り": "旧拼法", "過去形": "过去式",
    "過去分詞": "过去分词", "過去分詞形": "过去分词", "現在分詞形": "现在分词", "略": "简称",
    "略語": "缩略语", "略称": "简称", "別表記": "另一种写法", "別綴": "另一种拼写",
}
VARIANTS = {"異表記": "alternative spelling", "別形": "alternative form", "略": "abbreviation",
            "略称": "abbreviation", "異称": "alternative name", "別称": "another name", "旧称": "former name"}


def reference(wid, zh, en, ja):
    """Translate whole explicit relational glosses, never the first part of a definition."""
    if wid.startswith("wje:") and not zh:
        m = re.fullmatch(r'["「]?([a-zA-Z][a-zA-Z ’\'-]{0,58}?)["」]? *の([^の。 ]+)。?', ja)
        if m and m[2] in FORMS:
            return m[1].strip() + " 的" + FORMS[m[2]]
    if wid.startswith("cc:") and not ja:
        m = re.fullmatch(r"(old variant of|variant of|see|also written|abbr\. for) ([一-鿿]{1,26})(?:\|[一-鿿]+)?\[[^\[\]]+\]", en)
        if m:
            suffix = {"variant of": "の異体表記", "old variant of": "の旧表記", "see": "を参照",
                      "also written": "とも書く", "abbr. for": "の略称"}
            return "「" + m[2] + "」" + suffix[m[1]]
        m = re.fullmatch(r"surname ([A-Za-zü:]+)", en)
        if m:
            return "中国の姓（" + m[1] + "）"
    if wid.startswith("wzj:") and not en:
        m = re.fullmatch("[「]?([一-鿿ぁ-ヺ々ー]{1,16})[」]?的舊字體形式。?", zh)
        if m:
            return "traditional Japanese form of " + m[1]
    if wid.startswith("wjz:") and not en:
        m = re.fullmatch(r"[「]?([一-鿿]{1,14})[」]?の([^の。 ]+)。?", ja)
        if m and m[2] in VARIANTS:
            return VARIANTS[m[2]] + " of " + m[1]


def records(path=PATH):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")
        if reader.fieldnames != HEADER:
            raise ValueError("Unexpected link header")
        yield from reader


def apply(db, path=PATH):
    links, counts, fields = {}, Counter(), Counter()
    for r in records(path):
        wid, method, field = r["id"], r["method"], r["field"]
        refs = r["evidence"].split(",")
        scores = r["similarity"].split(",")
        if (wid in links or method not in METHODS or field not in LANG or
                not LANG[field].fullmatch(r["value"]) or not 1 <= len(r["value"]) <= 34 or
                len(refs) != (2 if method == "triangle" else 1) or wid in refs or
                len(set(refs)) != len(refs) or any(not re.fullmatch("[A-Za-z0-9:-]+", s) for s in refs)
                or len(scores) != 4 or not all(0 <= float(n) <= 1 for n in scores)):
            raise ValueError("Invalid cross-language link: " + wid)
        if (method == "editor") != (refs == ["project"]):
            raise ValueError("Invalid editorial reference: " + wid)
        links[wid] = r
    updates = {f: [] for f in LANG}
    query = """SELECT ordinal,id,label,zh,pinyin,en,ipa,ja,kana FROM senses
               WHERE (zh='')+(en='')+(ja='')=1 ORDER BY ordinal"""
    for ordinal, wid, *row in db.execute(query):
        field = tuple(LANG)[row[1::2].index("")]
        match = links.pop(wid, None)
        value = reference(wid, *row[1::2])
        if match:
            if match["field"] != field or fingerprint(*row) != match["fingerprint"] or value:
                raise ValueError("Review stale or redundant link: " + wid)
            method, value = match["method"], match["value"]
        elif value:
            method = "reference"
        else:
            continue
        updates[field].append((value, ordinal))
        counts[method] += 1
        fields[field] += 1
    if links:
        raise ValueError("Missing or non-bilingual target: " + next(iter(links)))
    for field, rows in updates.items():
        db.executemany(f"UPDATE senses SET {field}=?,label=label||' · 补译' WHERE ordinal=?", rows)
    return dict(added=sum(counts.values()), fields=dict(fields), methods=dict(counts))
