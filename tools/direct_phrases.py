"""Pinned, sense-specific Chinese/Japanese pairs. Never join two lists via English."""
from collections import Counter, defaultdict
import csv
import re

from build_dictionary import ROOT, normalize

PATH = ROOT / "data/direct-phrases.tsv"


def phrases(path=PATH):
    seen, pairs = set(), set()
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.reader(file, delimiter="\t")
        if next(reader, None) != "id source original zh ja kana en note aliases".split():
            raise ValueError("Bad direct phrase header")
        for code, source, original, zh, ja, reading, en, note, aliases in reader:
            forms = [] if aliases == "-" else aliases.split("|")
            pair = normalize(zh), normalize(ja)
            if (not re.fullmatch(r"[dp]\d{3}", code) or code in seen or pair in pairs
                    or not re.fullmatch(r"(?:ja|zh):[1-9]\d*|project", source)
                    or (source == "project") != code.startswith("p")
                    or original not in [zh, *forms] or not re.fullmatch("[ぁ-ゖー]+", reading)
                    or not re.search("[A-Za-z]", en) or not re.search("[一-鿿]", zh)
                    or not re.search("[一-鿿ぁ-ヶ]", ja)
                    or not all(t and t.strip() == t for t in (zh, ja, en, note, *forms))):
                raise ValueError("Invalid or duplicate direct expression: " + code)
            seen.add(code)
            pairs.add(pair)
            terms = sorted(set(map(normalize, (zh, ja, reading, en, *forms))))
            yield source, original, ("expr:" + code, "熟语 · " + note, zh, "", en, "", ja, reading), terms


def check_pairs(edition, articles):
    """Validate raw spellings and article numbers during the existing dump pass."""
    expected = defaultdict(list)
    for source, original, row, _ in phrases():
        if source.startswith(edition + ":"):
            expected[int(source.split(":")[1])].append((original, row[6]))
    for line, item in articles:
        for zh, ja in expected.pop(line, ()):
            word, other, targets = (zh, ja, {"ja"}) if edition == "zh" else (ja, zh, {"zh", "cmn"})
            if (item.get("lang_code") != edition or item.get("word") != word or
                    not any(t.get("word") == other and t.get("lang_code") in targets
                            for t in item.get("translations", []))):
                raise ValueError(f"Direct translation changed at {edition}:{line}")
        yield line, item
    if expected:
        raise ValueError(f"Missing {edition} translation table entries: {sorted(expected)}")


def append_phrases(db):
    # Append after all alignment work to keep old ordinals and all original links stable.
    counts = Counter()
    for source, _, record, terms in phrases():
        cursor = db.execute("INSERT INTO senses(id,label,zh,pinyin,en,ipa,ja,kana) VALUES(?,?,?,?,?,?,?,?)",
                            record)
        db.executemany("INSERT INTO lookup VALUES(?,?)", [(term, cursor.lastrowid) for term in terms])
        counts[source.split(":")[0]] += 1
    return dict(counts)
