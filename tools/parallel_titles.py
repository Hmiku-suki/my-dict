"""Checked encyclopedic titles. Ignore collisions, even if one label is more popular."""
from collections import defaultdict
import re
import unicodedata

from jitendex import forms

DISAMBIG = re.compile(r" *\(([^()]+)\)$")
TYPE = re.compile(r"(?i)(?:\d{4} )?(?:[a-z-]+ )*(film|movie|novel|manga|book|anime|play|song|"
                  r"album|series|university|company|brand|magazine|station|game|band|airline|"
                  r"organization|newspaper|corporation|railway|team|opera|airport|network|group|"
                  r"manufacturer|character|painting|show|poem|story|comics|software|website|channel|island)")
NON_TITLE = re.compile(r"[^a-z0-9一-鿿ぁ-ヺ々ー]")
HAN = re.compile("[一-鿿]")


def title(value):
    value = unicodedata.normalize("NFKC", value).casefold().replace("・", "")
    value = re.sub("[À-ž]", lambda m: unicodedata.normalize("NFKD", m[0]), value)
    return NON_TITLE.sub("", value)


def clean_english(value):
    m = DISAMBIG.search(value)
    if m and TYPE.fullmatch(m[1]):
        value = value[:m.start()]
    return title(value)


def coordinates(word, en, proper):
    english = set()
    for gloss in en.split(" / "):
        english.add(clean_english(gloss) if proper else title(gloss))
        for name in re.findall(r"\(([A-Z][a-z]{2,} [a-z]{3,})\)", gloss):
            english.add(title(name))
    for form, _ in forms(word):
        ja = title(form)
        if not re.search("[一-鿿ぁ-ヺ]", ja) or len(ja) < 2:
            continue
        for e in sorted(english):
            if len(e) >= 3 and ja != e:
                yield ja, e


def japanese_names(records, entities, simplify):
    """Require a Japanese title or direct redirect plus a matching English label."""
    wanted = defaultdict(set)
    genres = {}
    for wid, word, english, _ in records:
        genres[wid] = {TYPE.fullmatch(g)[1].lower() for g in re.findall(r"\(([^()]+)\)", english) if TYPE.fullmatch(g)}
        for pair in coordinates(word, english, wid.startswith("jm:5")):
            wanted[pair].add(wid)
    found = defaultdict(set)
    for qid, zh, en, ja, aliases in entities:
        if "(" in zh or not HAN.search(zh):
            continue
        base = clean_english(en)
        for alias in [ja, *aliases]:
            key = title(alias), base
            if key in wanted and len(wanted[key]) == 1:
                wid = next(iter(wanted[key]))
                qualifier = DISAMBIG.search(en)
                if qualifier and genres[wid] and not any(g in qualifier[1].lower() for g in genres[wid]):
                    continue
                found[wid].add((simplify(zh), qid))
    return {wid: next(iter(values)) for wid, values in found.items() if len(values) == 1}
