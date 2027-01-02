"""Reopen the original, hash-locked web snapshots and compare the frozen search results."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

from build_dictionary import digest, ROOT
from search_links import sources
from web_terms import entities, translation_tables

# Rolling exports are never silently replaced with newer content.
SUPPLEMENT = {
    "Chinese.gz": "9663c01322014cea417fbe4812cc073ca2d6a6998946edb244bf4f26853819c9",
    "Japanese.gz": "1e0b1e48498e5af6665bad258c5b713b824ff6cc8f6b7d8d9e33c2ad89838158",
    "de.gz": "509e57bd4a92ae2ff7723634bb38d988d3ca86f7d490495b9ffe241aed27a474",
    "es.gz": "8ca3155e8ecd0f421c1787677e25f5b00b15172c275741f11a71547de2d6df88",
    "fr.gz": "ae220d95994abb63b7d74746af3cf17533c1286ddb8e51dc743b699b3bc66951",
    "ko.gz": "2250c1e2da72eb9af7b9225fc2661a0312016ec6186918bf7bf956a2e7b6ca88",
    "ru.gz": "27f3424d94d37a7103b7704e265b3e6bc1f39909cfe5903b855886ad5c2226e9",
}
EDITIONS = {"en": "enwiktionary-en.gz", "ja": "jawiktionary.gz", "zh": "zhwiktionary.gz"}
LANG = ("zh", "en", "ja")
TAGS = {"traditional", "simplified", "kanji", "hiragana", "katakana", "masculine", "feminine", "neuter", "singular"}


def groups(article, edition):
    """An article may have several translation tables even in the same numbered sense."""
    if article.get("lang_code") != edition:
        return
    senses = article.get("senses", [])
    tables = {}
    for section, part in enumerate((article, *senses)):
        for pos, word in enumerate(part.get("translations", []), 1):
            lang = word.get("lang_code")
            if lang == "cmn":
                lang = "zh"
            if lang not in LANG or lang == edition or not word.get("word") or set(word.get("tags", [])) - TAGS:
                continue
            gloss = word.get("sense", "").strip()
            number = str(word.get("sense_index", ""))
            if not gloss and not section and not number and len(senses) != 1:
                continue
            if not gloss and number and not number.isdigit():
                continue
            key = section, gloss, number
            first, words = tables.setdefault(key, (pos, [[], [], []]))
            words[LANG.index(lang)].append(word["word"])
    for (section, gloss, number), (first, words) in tables.items():
        if edition in LANG:
            words[LANG.index(edition)].append(article["word"])
        if sum(bool(part) for part in words) >= 2:
            yield f"{section}:{first}", [article["word"], article["pos"], section, gloss, number, *words]


def verify(folder, extra, part):
    lock = json.loads((ROOT / "data/sources.lock.json").read_text(encoding="utf-8"))
    hits = sources()
    by_line = defaultdict(set)
    for ref in hits:
        if ref.startswith("kt:"):
            _, edition, n, *_ = ref.split(":")
            by_line[edition].add(int(n))
        elif ref.startswith(("kz:", "kj:")):
            tag, n, _ = ref.split(":")
            by_line[tag].add(int(n))
    found = defaultdict(list)

    def check(path):
        expected = SUPPLEMENT[path.name] if path.name in SUPPLEMENT else lock[path.name]["sha256"]
        if digest(path) != expected:
            raise ValueError(f"Wrong snapshot: {path}")

    if part in ("all", "wiki"):
        for name in lock:
            if name.startswith("jawiki-"):
                check(folder / name)
        for ref, zh, en, ja, _ in entities(folder):
            if ref in hits:
                found[ref].append([zh, en, ja])
    if part in ("all", "dict"):
        for edition, lines in by_line.items():
            name = {"kz": "Chinese.gz", "kj": "Japanese.gz"}.get(edition, edition + ".gz")
            path = folder / EDITIONS[edition] if edition in EDITIONS else extra / name
            check(path)
            with gzip.open(path) as stream:
                for n, raw in enumerate(stream, 1):
                    if n not in lines:
                        continue
                    article = json.loads(raw)
                    if edition in ("kz", "kj"):
                        for i, sense in enumerate(article["senses"], 1):
                            ref = f"{edition}:{n}:{i}"
                            if ref in hits:
                                found[ref].append([article["word"], article.get("pos"), sense.get("glosses", [])])
                    else:
                        page = f"kt:{edition}:{n}"
                        for suffix, group in groups(article, edition):
                            for ref in (page, f"{page}:{suffix}"):
                                if ref in hits:
                                    found[ref].append(group)
        for line, group, en, zh, ja in translation_tables(folder):
            ref = f"we:{line}:{group}"
            if ref in hits:
                found[ref].append([en, zh, ja])
    for ref, expected in hits.items():
        if part == "all" or (part == "wiki") == ref.startswith("Q"):
            if found.get(ref) != expected:
                raise ValueError("Different search results for " + ref)
    print("Verified source references:", len(found))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=ROOT / "build/sources")
    cli.add_argument("--extra", type=Path, default=ROOT / "build/search-sources")
    cli.add_argument("--part", choices=("all", "wiki", "dict"), default="all")
    args = cli.parse_args()
    verify(args.folder, args.extra, args.part)
