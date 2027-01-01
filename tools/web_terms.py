"""Read locked Wikimedia exports as data only. No SQL from a dump is executed."""
from collections import defaultdict
import gzip
import json
import re
import unicodedata

PAGE = re.compile(rb"^\((\d+),0,'((?:[^'\\]|\\.)*)',([01]),")
LINK = re.compile(rb"^\((\d+),'(zh|en)','((?:[^'\\]|\\.)*)'\)[,;]")
ITEM = re.compile(rb"^\((\d+),'wikibase_item','(Q\d+)',")
DISAMBIG = re.compile(rb"^\((\d+),'disambiguation',")
REDIRECT = re.compile(rb"^\((\d+),0,'((?:[^'\\]|\\.)*)','',''\)[,;]")


def plain(value):
    value = value.decode().replace("_", " ").replace("\\'", "'").replace('\\"', '"')
    return "" if "\\" in value else unicodedata.normalize("NFKC", value).strip()


def entities(folder):
    """Japanese titles with BOTH sitelinks, excluding disambiguation and section redirects."""
    def lines(kind):
        with gzip.open(folder / ("jawiki-20261201-" + kind + ".sql.gz")) as data:
            yield from data
    links = {"en": {}, "zh": {}}
    for line in lines("langlinks"):
        if b",'en'," not in line and b",'zh'," not in line:
            continue
        m = LINK.match(line)
        if m:
            links[m[2].decode()][int(m[1])] = plain(m[3])
    ids = links["zh"].keys() & links["en"].keys()
    if not ids:
        raise ValueError("No paired language links")
    qids = {}
    for line in lines("page_props"):
        if b"'disambiguation'" in line:
            m = DISAMBIG.match(line)
            if m:
                ids.discard(int(m[1]))
        elif b"'wikibase_item'" in line:
            m = ITEM.match(line)
            if m and int(m[1]) in ids:
                qids[int(m[1])] = m[2].decode()
    mapping = {}
    for line in lines("redirect"):
        m = REDIRECT.match(line)
        if m:
            mapping[int(m[1])] = plain(m[2])
    titles, aliases = {}, defaultdict(list)
    for line in lines("page"):
        m = PAGE.match(line)
        if not m:
            continue
        key = int(m[1])
        if key in ids and key in qids and m[3] == b"0":
            titles[key] = plain(m[2])
        elif key in mapping and m[3] == b"1":
            aliases[mapping[key]].append(plain(m[2]))
    for key, title in titles.items():
        zh, en = links["zh"][key], links["en"][key]
        if (not title or not en or not re.search("[一-鿿]", zh) or len(zh) > 65 or
                any(re.search(r"[:#<>\[\]{}\x00-\x1f]|消歧|曖昧さ回避|一覧$|^List of ", t)
                    for t in (zh, en, title))):
            continue
        yield qids[key], zh, en, title, aliases.get(title, [])


def translation_tables(folder):
    """Only language pairs explicitly linked by the same translation sense on en.wiktionary."""
    with gzip.open(folder / "enwiktionary-en.gz") as f:
        for line, raw in enumerate(f, 1):
            if b'"translations"' not in raw or b'"ja"' not in raw or (b'"zh"' not in raw and b'"cmn"' not in raw):
                continue
            article = json.loads(raw)
            en = article.get("word", "")
            if article.get("lang_code") != "en" or not re.fullmatch("[A-Za-z][A-Za-z ’'-]{1,60}", en):
                continue
            groups = defaultdict(lambda: defaultdict(set))
            sections = [article, *article.get("senses", ())]
            for i, t in ((i, t) for i, part in enumerate(sections) for t in part.get("translations", [])):
                lang = t.get("lang_code")
                if lang == "cmn":
                    lang = "zh"
                if lang not in ("ja", "zh") or t.get("tags") or t.get("topics"):
                    continue
                sense = t.get("sense", "").strip()
                if not sense and len(article.get("senses", [])) != 1:
                    continue
                values = re.split(r"\s*/\s*", t.get("word", ""))
                pattern = r"[一-鿿]{1,20}" if lang == "zh" else r"[一-鿿ぁ-ヺー々]{1,32}"
                if values and all(re.fullmatch(pattern, v) for v in values):
                    groups[i, sense][lang].update(values)
            for number, terms in enumerate(groups.values(), 1):
                if terms["ja"] and terms["zh"]:
                    yield line, number, en, sorted(terms["zh"]), sorted(terms["ja"])
