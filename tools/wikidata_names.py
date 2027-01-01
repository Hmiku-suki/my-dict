"""Refresh CC0 entity names for Japanese proper names. Optional, build-time network only."""
import argparse
import csv
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from build_dictionary import ROOT, normalize
from jitendex import forms, HAN, BAD

FILE = ROOT / "data/wikidata-names.tsv"
CACHE = ROOT / "build/wikidata"
URL = "https://www.wikidata.org/w/api.php"
COLUMNS = ["qid", "ja", "en", "zh"]


def name(text):
    return unicodedata.normalize("NFKC", text).strip()


def title_key(english):
    # A parenthetical qualifier can distinguish a place, an aircraft or a film.
    # Never strip it to force a match to the title of an unrelated entity.
    if "(" in english or " / " in english:
        return ""
    return name(english)


def names(doc):
    if "error" in doc or "entities" not in doc:
        raise ValueError(doc.get("error", "Invalid Wikidata response"))
    for qid, entity in doc["entities"].items():
        if not re.fullmatch("Q[1-9][0-9]*", qid):
            continue
        labels = entity.get("labels") or {}
        links = entity.get("sitelinks") or {}
        zh = next((labels[k]["value"] for k in ("zh-hans", "zh-cn", "zh") if k in labels), "")
        if not HAN.search(zh) or BAD.search(zh) or len(zh) > 64 or "消歧" in zh:
            continue
        # Both Wikipedia titles and both labels must agree on the very same entity.
        ja, en = (labels.get(k, {}).get("value", "") for k in ("ja", "en"))
        if not ja or not en or "zhwiki" not in links:
            continue
        if any(links.get(k + "wiki", {}).get("title") != val for k, val in (("ja", ja), ("en", en))):
            continue
        yield qid, ja, en, zh


def batches(words):
    group = []
    for term in sorted(words):
        if group and (len(group) >= 45 or len(urlencode({"titles": "|".join(group + [term])})) > 4300):
            yield group
            group = []
        group.append(term)
    if group:
        yield group


def fetch(group):
    url = URL + "?" + urlencode(dict(action="wbgetentities", format="json", sites="enwiki",
        titles="|".join(group), props="labels|sitelinks", languages="zh-hans|zh-cn|zh|ja|en",
        sitefilter="zhwiki|jawiki|enwiki", maxlag=10))
    path = CACHE / (sha256(url.encode()).hexdigest() + ".json")
    if path.is_file():
        return json.loads(path.read_bytes())
    time.sleep(1)
    request = Request(url, headers={"User-Agent": "SanYuDictionary/0.7 (https://github.com/Hmiku-suki/my-dict)"})
    for attempt in range(4):
        try:
            with urlopen(request, timeout=35) as res:
                doc = json.load(res)
            if doc.get("error", {}).get("code") != "maxlag":
                break
            time.sleep(10 * (attempt + 1))
        except (URLError, TimeoutError) as error:
            if attempt == 3 or (isinstance(error, HTTPError) and error.code not in (429, 502, 503, 504)):
                raise
            wait = int(error.headers.get("Retry-After", 10)) if isinstance(error, HTTPError) else 10
            time.sleep(max(wait, 10 * (attempt + 1)))
    list(names(doc))
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return doc


def read_names():
    table = {}
    with FILE.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            key = (name(row["ja"]), name(row["en"]))
            if key in table or not re.fullmatch("Q[1-9][0-9]*", row["qid"]) or not HAN.search(row["zh"]) or BAD.search(row["zh"]):
                raise ValueError("Invalid or duplicate Wikidata entry")
            table[key] = (row["qid"], row["zh"])
    return table


def match(table, word, english):
    title = title_key(english)
    keys = {(name(form), title) for form, _ in forms(word)
            if title and name(form).casefold() != title.casefold()}
    hits = {table[key] for key in keys if key in table}
    if len(hits) == 1:
        return hits.pop()


def add_names(db, pending, stats):
    table = read_names()
    seen = Counter(match(table, word, english) for wid, word, english, _ in pending if wid.startswith("jm:5"))
    remaining = []
    for row in pending:
        wid, word, english, reason = row
        hit = match(table, word, english) if wid.startswith("jm:5") and reason == "no_unique_match" else None
        if hit is None or seen[hit] != 1:
            remaining.append(row)
            continue
        _, translation = hit
        db.execute("UPDATE senses SET zh=? WHERE id=?", (translation, wid))
        before = db.total_changes
        db.execute("INSERT OR IGNORE INTO lookup SELECT ?,ordinal FROM senses WHERE id=?",
                   (normalize(translation), wid))
        stats["postings"] += db.total_changes - before
        stats["wikidata"] += 1
        stats["translated"] += 1
        stats[reason] -= 1
    return remaining


def refresh(db, limit):
    CACHE.mkdir(parents=True, exist_ok=True)
    pairs = Counter()
    for word, english in db.execute("SELECT ja,en FROM senses WHERE id GLOB 'jm:5??????:*'"):
        title = title_key(english)
        if not title or "|" in title or len(title) > 100:
            continue
        for written in {name(form) for form, _ in forms(word)}:
            if written.casefold() != title.casefold():
                pairs[written, title] += 1
    entries = set()
    queries = list(batches({en for _, en in pairs}))
    for n, group in enumerate(queries[:limit], 1):
        for row in names(fetch(group)):
            if pairs[name(row[1]), name(row[2])] == 1:
                entries.add(row)
        if n % 10 == 0 or n == 1:
            print(n, "/", len(queries), "validated names", len(entries), flush=True)
    if limit is None:
        destination = CACHE / FILE.name
        with destination.open("w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out, delimiter="\t", lineterminator="\n")
            writer.writerow(COLUMNS)
            writer.writerows(sorted(entries))
        print(destination, len(entries))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="JMdict staging database")
    parser.add_argument("--limit", type=int, help="probe a few batches without replacing candidate output")
    args = parser.parse_args()
    conn = sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        refresh(conn, args.limit)
    finally:
        conn.close()
