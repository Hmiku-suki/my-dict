"""Use only the two original Wiktextract editions. Never join through an English gloss."""
from collections import defaultdict
from build_dictionary import normalize
from direct_phrases import check_pairs
import gzip
import json
import re

LANG = {"zh": "中", "ja": "日", "en": "英"}
PHRASES = {"phrase", "proverb", "idiom"}
POS = {"noun": "名", "adj": "形", "verb": "动", "adv": "副", "pron": "代",
       "intj": "叹", "adj_noun": "形容动词", "conj": "连", "prep": "介",
       "abbrev": "缩写", "particle": "助", "num": "数", "classifier": "量",
       "phrase": "熟语", "proverb": "谚语", "idiom": "惯用语"}
QUALIFIERS = {"archaic": "古", "obsolete": "旧", "dated": "旧", "rare": "罕",
              "slang": "俚", "colloquial": "口", "vulgar": "粗俗", "derogatory": "贬",
              "figuratively": "比喻", "dialectal": "方言", "honorific": "敬",
              "polite": "礼貌", "literary": "书面", "informal": "非正式"}
LANGUAGE = re.compile(rb'"lang_code": "(ja|en|zh)"')
BAD = re.compile(r"[\[\]{}<>]|https?://|(?i:template):|尚未創建|尚未创建|(?:^|\s)(?:參見|参见|詳見|詳しくは|参照)|日本語(?:語義\d+)?に同じ|^.{0,16}の漢字表記")
HAN = re.compile(r"[\u3400-\u9fff]")
KANA = re.compile(r"[ぁ-ヿ]")
EXPR = re.compile(r"成語|成语|慣用|惯用|熟語|熟语|ことわざ|谚语|諺語|俗語|俗语|歇后语|歇後語|惯用语|俚語|俚语")


def articles(folder, edition):
    with gzip.open(folder / (edition + "wiktionary.gz")) as stream:
        for line, raw in enumerate(stream, 1):
            if LANGUAGE.search(raw, 0, 240):
                item = json.loads(raw)
                if item.get("lang_code") in LANG:
                    yield line, item


def variants(item):
    """Only accept variants explicitly supplied for this word, never arbitrary readings."""
    word = item["word"]
    aliases = []
    for form in item.get("forms", ()):
        value = form.get("form", "")
        tags = set(form.get("tags", ()))
        code = item["lang_code"]
        if code == "zh" and tags & {"Simplified-Chinese", "Traditional-Chinese"} and "alternative" not in tags:
            aliases.append(value)
        elif code == "ja" and value == word and "canonical" in tags:
            parts = value
            for kanji, ruby in form.get("ruby", []):
                parts = parts.replace(kanji, ruby, 1)
            if KANA.search(parts) and not HAN.search(parts):
                aliases.append(parts)
        elif code == "en" and tags & {"plural", "past", "present", "participle"}:
            if re.fullmatch("[A-Za-z'-]+", value):
                aliases.append(value)
    return [a for a in aliases if a and a != word]


def wiki_rows(edition, line, item):
    word, code, pos = item["word"], item["lang_code"], item["pos"]
    if pos not in (*POS, "unknown") or not word.strip() or len(word) > 110:
        return
    phrase = (pos in PHRASES or EXPR.search(item.get("pos_title", "")) or
              any(EXPR.search(c) for c in item.get("categories", [])))
    if edition == code and not phrase:
        return
    if code == "en" and not re.search("[A-Za-z]", word):
        return
    if code != "en" and not (KANA.search(word) or HAN.search(word)):
        return
    if code == "zh" and KANA.search(word):
        return
    terms = [word, *variants(item)]
    visited = set()
    for number, sense in enumerate(item.get("senses", []), 1):
        tags = sense.get("tags", [])
        if any(t in tags for t in ("form-of", "alt-of", "no-gloss", "romanization")):
            continue
        if sense.get("form_of") or sense.get("alt_of"):
            continue
        gloss = " / ".join(dict.fromkeys(sense.get("glosses", []))).strip()
        gloss = re.sub(r"^" + re.escape(word) + r"【[ぁ-ヿー]+】\s*", "", gloss)
        gloss = re.split(r"(?:例句|例文)[:：]", gloss, maxsplit=1)[0].strip()
        gloss = " ".join(gloss.split())
        if not gloss or gloss in visited or len(gloss) > 220 or BAD.search(gloss):
            continue
        if gloss.strip("。，、. ") in terms or not (HAN.search(gloss) or (edition == "ja" and KANA.search(gloss))):
            continue
        visited.add(gloss)
        q = [QUALIFIERS[t] for t in tags if t in QUALIFIERS]
        part = POS.get(pos, "")
        if phrase and pos not in PHRASES:
            part = "熟语"
        if code == "en" and " " in word and not part:
            part = "短语"
        label = " · ".join(x for x in ("维基词典", LANG[code] + "→" + LANG[edition], part, *q) if x)
        fields = {"en": "", "ja": "", "zh": ""}
        fields[code] = word
        note = ""
        if code == edition:
            note = gloss
        else:
            fields[edition] = gloss
        identifier = f"w{edition[0]}{code[0]}:{line}:{number}"
        yield (identifier, label, fields["zh"], note if edition == "zh" else "",
               fields["en"], "", fields["ja"], note if edition == "ja" else ""), terms


def reverse_key(record, terms, dictionary_heads):
    """Index a single complete gloss only if independently attested as a word."""
    wid, label, zh, _, _, _, ja, _ = record
    if not wid.startswith(("wjz:", "wzj:")):
        return
    if any(mark in label for mark in (" · 古", " · 旧", " · 罕", " · 方言")):
        return
    language, text = ("zh", zh) if wid.startswith("wzj:") else ("ja", ja)
    word = text.removesuffix("。").removesuffix(".")
    if not re.fullmatch("[一-鿿ぁ-ヺー]{2,8}", word) or word not in dictionary_heads[language]:
        return
    if normalize(word) not in {normalize(term) for term in terms}:
        return word


def translation_groups(edition, line, item):
    """Only use translations explicitly grouped under one meaning on one page."""
    if item["lang_code"] != edition or item.get("pos") not in POS:
        return
    groups = defaultdict(lambda: defaultdict(set))
    for translation in item.get("translations", ()):
        lang = translation.get("lang_code")
        if lang == "cmn":
            lang = "zh"
        if lang in LANG and lang != edition:
            groups[translation.get("sense", "").strip()][lang].add(translation.get("word", "").strip())
    seen = set()
    for number, (sense, group) in enumerate(groups.items(), 1):
        if not sense and len(item.get("senses", ())) != 1:
            continue
        if len(group) != 2 or any(len(values) != 1 for values in group.values()):
            continue
        words = {lang: next(iter(values)) for lang, values in group.items()}
        words[edition] = item["word"]
        zh, en, ja = words["zh"], words["en"], words["ja"]
        if (not re.fullmatch("[一-鿿]{1,16}", zh) or not re.fullmatch("[一-鿿ぁ-ヺ々ー]{1,24}", ja)
                or not re.fullmatch("[A-Za-z][A-Za-z '’-]{0,60}", en) or (zh, en, ja) in seen):
            continue
        seen.add((zh, en, ja))
        label = "维基词典 · 三语 · " + POS[item["pos"]]
        yield (f"wt{edition[0]}:{line}:{number}", label, zh, "", en, "", ja, ""), [zh, en, ja, *variants(item)]


def wiktionary(folder, stats, heads):
    # CC-CEDICT and JMdict were imported first. Do not validate a gloss against itself.
    dictionary_heads = {lang: frozenset(heads[lang]) for lang in ("zh", "ja")}
    reverse = {"zh": set(), "ja": set()}
    for edition in ("zh", "ja"):
        stream = articles(folder, edition)
        if folder is not None:
            stream = check_pairs(edition, stream)
        for line, item in stream:
            for record, terms in translation_groups(edition, line, item):
                stats["trilingual_" + edition] += 1
                yield record, terms
            for record, terms in wiki_rows(edition, line, item):
                stats[item["lang_code"] + "_to_" + edition] += 1
                heads[item["lang_code"]].add(item["word"])
                key = reverse_key(record, terms, dictionary_heads)
                if key:
                    terms = [*terms, key]
                    reverse[edition].add(normalize(key))
                    stats["reverse_postings"] += 1
                yield record, terms
    for lang, words in reverse.items():
        stats["reverse_keys_" + lang] = len(words)
