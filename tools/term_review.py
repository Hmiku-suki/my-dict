"""Read-only review of specialist senses against local catalogues and translation models."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from hashlib import sha256
import html
import json
from pathlib import Path
import re
import sqlite3
import unicodedata
from xml.etree import ElementTree

from fixed_core import FIELDS, SIZE, SOURCES, records

PAIRS = ("en_zh", "en_ja", "zh_en", "ja_en")
JOGMEC = "https://journal.jogmec.go.jp"


MOJ_19 = "3a2b06121f675241fe0ad00f2e77524198871e7ed45a4f305de49b0454fb8b97"
MOJ_HEADER = "用語 読み 訳語候補番号 訳語候補 使い分け基準 用例(和文) 用例(英文) 用例出典 注釈1 注釈2".split()


def legal_terms(path):
    """Preserve official alternatives and scope. No splitting of legal qualifications."""
    if sha256(path.read_bytes()).hexdigest() != MOJ_19:
        raise ValueError("Expected Ministry of Justice dictionary 19.0 (UTF-8 CSV)")
    with path.open(encoding="utf-8-sig", newline="") as file:
        data = csv.reader(file)
        if next(data, None) != MOJ_HEADER:
            raise ValueError("Unexpected Ministry of Justice columns")
        for number, row in enumerate(data, 1):
            if len(row) != len(MOJ_HEADER):
                raise ValueError(f"Invalid Ministry of Justice record {number}")
            ja, _, choice, en, scope = (" ".join(text.split()) for text in row[:5])
            if ja and en:
                yield f"moj:19:{number}", ("", en, ja), choice, scope


def catalogue(folder):
    """Join official labels by concept, discarding stale or untranslated HPO rows."""
    if (folder / "moj.csv").exists():
        for key, labels, _, _ in legal_terms(folder / "moj.csv"):
            yield key, labels
    hp = {}
    units = {}
    for lang in ("en", "zh", "ja"):
        units[lang] = {}
        root = ElementTree.parse(folder / lang)
        for node in root.findall('.//unitLength[@type="long"]/unit'):
            label = node.findtext("displayName")
            if label and label != "↑↑↑":
                units[lang]["unit:" + node.attrib["type"]] = label
        if lang == "en":
            continue
        hp[lang] = {}
        with (folder / ("hp-" + lang)).open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if (row["translation_status"] == "OFFICIAL" and row["predicate_id"] == "rdfs:label"
                        and row["translation_language"] == lang and row["source_language"] == "en"
                        and row["translation_value"] not in ("", "NA")):
                    hp[lang][row["subject_id"]] = (row["source_value"], row["translation_value"])
    for key, (en, zh) in hp["zh"].items():
        if key in hp["ja"] and en == hp["ja"][key][0]:
            yield key, (zh, en, hp["ja"][key][1])
    for key in sorted(set.intersection(*(set(m) for m in units.values()))):
        yield key, tuple(units[lang][key] for lang in FIELDS)

    pattern = re.compile(r'<a href="(/oilgas/termsearch/list/[^"]+)">\s*<span>([^<]+)</span>'
                         r'.*?<td lang="en">([^<]+)</td>', re.S)
    for path in sorted(folder.glob("jog-g*")):
        for section in path.read_text(encoding="utf-8").split('class="m-search-result-term">')[1:]:
            match = pattern.search(section)
            if match:
                href, ja, english = match.groups()
                for term in re.split(r", |、|; |；", html.unescape(english)):
                    if term.strip():
                        yield JOGMEC + href, ("", term.strip(), html.unescape(ja))


def matches(terms, values, lang):
    """Only a headword match. Never assign a meaning from it."""
    i = FIELDS.index(lang)
    heads = {h.casefold() for h in values[lang].split("／") if h}
    return any(t[i].casefold() in heads for t in terms)


def head_language(wid):
    return {"wzj": "ja", "wjj": "ja", "wnja": "ja", "cc": "zh",
            "wjz": "zh", "wzz": "zh", "cow": "zh"}.get(wid.partition(":")[0], "en")


def candidates(folder, queue, output):
    # Multiple senses of e.g. "shock" may have the same head. Emit all for review.
    index = defaultdict(set)
    for key, labels in catalogue(folder):
        for lang, label in zip(FIELDS, labels):
            if label:
                index[lang, label.casefold()].add(key)
    counts = Counter()
    with queue.open(encoding="utf-8", newline="") as f, output.open("x", encoding="utf-8") as dst:
        dst.write("id\tfingerprint\tconcept\n")
        for row in csv.DictReader(f, delimiter="\t"):
            if row["priority"] != "3":
                continue
            lang = head_language(row["id"])
            keys = {k for head in row[lang].split("／") for k in index.get((lang, head.casefold()), ())}
            for key in sorted(keys):
                counts[key.partition(":")[0]] += 1
                dst.write(f"{row['id']}\t{row['fingerprint']}\t{key}\n")
    return dict(counts)


def translate(folder, pair, texts):
    import ctranslate2
    import sentencepiece
    model = folder / ("translate-" + pair + "-1_9" if "zh" in pair else pair)
    tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(model / "sentencepiece.model"))
    engine = ctranslate2.Translator(str(model / "model"), device="cpu", compute_type="int8",
                                    inter_threads=1, intra_threads=1)
    result = {}
    batch = sorted(set(texts))
    for start in range(0, len(batch), 128):
        group = batch[start:start + 128]
        src = tokenizer.encode(group, out_type=str)
        output = engine.translate_batch(src, beam_size=1, max_decoding_length=48, disable_unk=True)
        for text, prediction in zip(group, output):
            result[text] = tokenizer.decode(prediction.hypotheses[0]).replace("▁", " ").strip()
    return result


def normalize(text):
    # Keep signs, punctuation and character case in chemical formulas and units.
    return " ".join(unicodedata.normalize("NFC", text).split()).rstrip("。.")


def agreements(words, outputs):
    result = []
    for pair in PAIRS:
        target = normalize(words[pair[-2:]])
        if target and target == normalize(outputs[pair]):
            result.append(pair)
    return result


def review(db, folder, models, output, *, p3=False):
    table = defaultdict(list)
    if not p3:
        for key, labels in catalogue(folder):
            table[key].append(labels)
    chosen = {}
    for row in records(SOURCES, "id evidence"):
        wid = row["id"]
        proof = json.loads(row["evidence"])
        if p3:
            key = proof.get("subject")
            if key not in ("med", "law", "sci", "loan"):
                continue
        else:
            key = proof.get("term")
        if not key:
            continue
        entry = db.execute("SELECT zh,en,ja FROM senses WHERE id=? AND ordinal<=?", (wid, SIZE)).fetchone()
        if not entry or not all(entry) or wid in chosen:
            raise ValueError("Missing, incomplete or duplicate sense " + wid)
        values = dict(zip(FIELDS, entry))
        if not p3 and not matches(table[key], values, head_language(wid)):
            raise ValueError("No matching catalogue head for " + wid + " " + key)
        chosen[wid] = (key, values)
    if not chosen:
        raise ValueError("No reviewed terms")
    translations = {pair: translate(models, pair, (v[pair[:2]] for _, v in chosen.values()))
                    for pair in PAIRS}
    stats = Counter()
    with output.open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        columns = ["subject"] if p3 else ["concept", "catalogue_matches"]
        writer.writerow(["id", *columns, "exact_directions", *PAIRS])
        for wid, (key, words) in sorted(chosen.items()):
            results = {p: translations[p][words[p[:2]]] for p in PAIRS}
            agree = agreements(words, results)
            stats[len(agree)] += 1
            matched = [lang for i, lang in enumerate(FIELDS)
                       if any(words[lang].casefold() == labels[i].casefold() for labels in table[key])]
            metadata = [key] if p3 else [key, " ".join(matched)]
            writer.writerow([wid, *metadata, " ".join(agree), *results.values()])
    return dict(sorted(stats.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("build/lexicon/trilingual.db"))
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--catalogue", type=Path)
    source.add_argument("--p3", action="store_true", help="check the accepted medicine, law/finance, science and loanword batches")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--queue", type=Path, help="find candidate IDs only, without translating")
    mode.add_argument("--models", type=Path, help="check the reviewed specialist entries in the database")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.p3 and args.queue:
        parser.error("--p3 requires --models")
    if args.queue:
        print(candidates(args.catalogue, args.queue, args.out))
    else:
        with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
            print(review(connection, args.catalogue, args.models, args.out, p3=args.p3))
