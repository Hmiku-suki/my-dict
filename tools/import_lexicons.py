"""Stream dictionary releases into SYD records, preserving each source's sense boundaries."""
from collections import defaultdict
import csv
import gzip
import hashlib
import unicodedata
import re
import tarfile
import xml.etree.ElementTree as ET

from build_dictionary import ROOT, normalize


def unique(values):
    return list(dict.fromkeys(values))


def english_keys(glosses):
    # Whole equivalents only. Don't turn usage notes or fragments into translations.
    for text in glosses:
        if len(text) <= 80 and re.fullmatch(r"[A-Za-z][A-Za-z'’ -]*", text):
            yield text
            if text.startswith("to "):
                yield text[3:]


def mark_tone(match):
    syllable = match[1].replace("u:", "ü").replace("U:", "Ü").lower()
    if match[2] == "5":
        return syllable
    index = next((syllable.index(v) for v in ("a", "e", "ou") if v in syllable), None)
    if index is None:
        index = max((syllable.rfind(v) for v in "iouümn" if v in syllable), default=-1)
        vowels = [i for i, c in enumerate(syllable) if c in "iouü"]
        if vowels:
            index = vowels[-1]
    if index < 0:
        return match[0]
    mark = "\u0304\u0301\u030c\u0300"[int(match[2]) - 1]
    return unicodedata.normalize("NFC", syllable[:index+1] + mark + syllable[index+1:])


def pinyin_keys(pinyin):
    yield re.sub(r"([a-zA-Z:üÜ]+)([1-5])", mark_tone, pinyin)
    untoned = re.sub("[1-5]", "", pinyin)
    for form in (pinyin, untoned):
        yield form
        yield form.replace("u:", "ü").replace("U:", "Ü")
        yield form.replace("u:", "v").replace("U:", "V")


def cedict(source, stats, heads):
    with gzip.open(source / "cedict.gz", "rt", encoding="utf-8") as text:
        for line_no, line in enumerate(text, 1):
            if line.startswith("#"):
                continue
            match = re.fullmatch(r"(\S+) (\S+) \[([^]]+)\] /(.+)/", line.strip())
            if not match:
                raise ValueError(f"Bad CC-CEDICT line {line_no}")
            trad, simp, reading, gloss = match.groups()
            forms = unique([simp, trad])
            heads["zh"].update(forms)
            meanings = gloss.split("/")
            terms = [*forms, *pinyin_keys(reading), *english_keys(meanings)]
            stats["entries"] += 1
            yield (f"cc:{line_no}", "CC-CEDICT · 中英", "／".join(forms), reading,
                   " / ".join(meanings), "", "", ""), terms


def values(node, path):
    return [element.text for element in node.findall(path) if element.text]


def jm_senses(entry, stats, heads):
    seq = entry.findtext("ent_seq")
    if seq == "9999999":  # creation date record
        return
    stats["entries"] += 1
    written = {k.findtext("keb"): values(k, "ke_inf") for k in entry.findall("k_ele")}
    readings = entry.findall("r_ele")
    pos = []
    for number, sense in enumerate(entry.findall("sense"), 1):
        pos = values(sense, "pos") or pos
        glosses = [g.text for g in sense.findall("gloss")
                   if g.get("{http://www.w3.org/XML/1998/namespace}lang", "eng") == "eng" and g.text]
        if not glosses:
            stats["without_english"] += 1
            continue
        stagk, stagr = values(sense, "stagk"), values(sense, "stagr")
        terms = []
        pairs = defaultdict(list)
        for r in readings:
            kana = r.findtext("reb")
            if stagr and kana not in stagr:
                continue
            forms = [] if r.find("re_nokanji") is not None else [
                k for k in (values(r, "re_restr") or written) if k in written and (not stagk or k in stagk)]
            if not forms and (stagk or (written and r.find("re_nokanji") is None)):
                continue
            terms.extend([kana, *forms])
            if "search-only kana form" in values(r, "re_inf"):
                continue
            display = tuple(k for k in forms if "search-only kanji form" not in written[k])
            pairs[display].append(kana)
        if not pairs:
            stats["no_displayable_pair"] += 1
            continue
        heads["ja"].update(terms)
        # Show explicit pairs if different writings admit different readings.
        chunks = []
        for forms, kana in pairs.items():
            reading = "、".join(kana)
            chunks.append("、".join(forms) + "【" + reading + "】" if forms else reading)
        notes = pos + [v for tag in ("field", "misc", "dial", "s_inf") for v in values(sense, tag)]
        label = " · ".join(["JMdict", *unique(notes)])
        yield (f"jm:{seq}:{number}", label, "", "", " / ".join(glosses),
               "", "；".join(chunks), ""), [*terms, *english_keys(glosses)]


def jmdict(source, stats, heads):
    with gzip.open(source / "JMdict_e.gz") as xml:
        events = ET.iterparse(xml, events=("start", "end"))
        _, root = next(events)
        for event, node in events:
            if event == "end" and node.tag == "entry":
                yield from jm_senses(node, stats, heads)
                root.clear()


def member(archive, name):
    info = archive.getmember(name)
    if not info.isfile():
        raise ValueError(f"Invalid archive member {name}")
    return archive.extractfile(info)


def lexical_network(source, name, version):
    """Read native concept IDs. Local-only concepts are never joined by spelling."""
    words = defaultdict(list)
    concepts = {}
    with tarfile.open(source / (name + ".tar.xz")) as archive:
        with member(archive, f"{name}/{name}-{version}.xml") as xml:
            for _, node in ET.iterparse(xml):
                if node.tag == "LexicalEntry":
                    word = node.find("Lemma").attrib["writtenForm"]
                    forms = [f.attrib["writtenForm"] for f in node.findall("Form")
                             if f.get("script") in ("kana", "hira")]
                    for s in node.findall("Sense"):
                        words[s.attrib["synset"].split("-", 1)[1]].append((word, forms))
                    node.clear()
                elif node.tag == "Synset":
                    key = node.attrib["id"].split("-", 1)[1]
                    concepts[key] = node.get("ili"), " / ".join(values(node, "Definition"))
                    node.clear()
    return {key: (*concepts[key], lemmas) for key, lemmas in words.items()}


def english_concepts(source):
    with tarfile.open(source / "pwn.tar.gz") as archive:
        for part in ("noun", "verb", "adj", "adv"):
            exceptions = defaultdict(list)
            for line in member(archive, f"WordNet-3.0/dict/{part}.exc"):
                inflected, *lemmas = line.decode().split()
                for lemma in lemmas:
                    exceptions[lemma].append(inflected.replace("_", " "))
            for line in member(archive, f"WordNet-3.0/dict/data.{part}"):
                if line.startswith(b" "):
                    continue
                fields, definition = line.decode().split("|", 1)
                fields = fields.split()
                words, forms = [], []
                for i in range(int(fields[3], 16)):
                    lemma = re.sub(r"\((?:a|p|ip)\)$", "", fields[4 + 2 * i])
                    words.append(lemma.replace("_", " "))
                    forms.extend(exceptions[lemma.lower()])
                pos = "a" if fields[2] == "s" else fields[2]
                yield f"{fields[0]}-{pos}", words, definition.strip(), forms


def can_join(chinese, japanese):
    # Within the PWN 3.0 namespace also require a real ILI, identical on both sides.
    ids = [item[0] for item in (chinese, japanese) if item]
    return not ids or (len(set(ids)) == 1 and re.fullmatch(r"i\d+", ids[0] or "") is not None)


def selections():
    with (ROOT / "data/concepts.tsv").open(encoding="utf-8") as file:
        chosen = {row["synset"]: row for row in csv.DictReader(file, delimiter="\t")}
    if len(chosen) != 500:
        raise ValueError("Unexpected concept selection size")
    return chosen


def selected_record(record, choice):
    wid, label, chinese, _, english, definition, japanese, _ = record
    zh, ja = chinese.split("、")[int(choice["zh"])], japanese.split("、")[int(choice["ja"])]
    en = english.split(", ")[0]
    digest = hashlib.sha256("\t".join((zh, ja, en, definition)).encode()).hexdigest()
    if digest[:24] != choice["fingerprint"]:
        raise ValueError(f"Changed source for {wid}, review required")
    label = label.replace("同概念候选", "三语优选")
    return ("pick:" + wid[3:], label, zh, "", en, definition, ja, ""), [zh, ja, en]


def wordnet(source, stats, heads):
    selected = selections()
    zh = lexical_network(source, "cow", "1.1")
    ja = lexical_network(source, "wnja", "2.1")
    pos = {"n": "名词", "v": "动词", "a": "形容词", "r": "副词", "s": "形容词", "x": "其他"}

    def row(key, identifier, en, definition, terms, chinese, japanese):
        fields = []
        for code, data in (("zh", chinese), ("ja", japanese)):
            if not data:
                fields.extend(["", ""])
                continue
            _, note, lemmas = data
            words = unique(word for word, _ in lemmas)
            heads[code].update(words)
            fields.extend(["、".join(words), note])
            terms.extend(words)
            terms.extend(reading for _, forms in lemmas for reading in forms)
        label = "WordNet · " + pos[key[-1]]
        if sum(map(bool, (en, chinese, japanese))) > 1:
            label += " · 同概念候选"
        return (identifier, label, *fields[:2], ", ".join(en), definition, *fields[2:]), terms

    for key, en, definition, forms in english_concepts(source):
        stats["english_synsets"] += 1
        heads["en"].update(en)
        chinese, japanese = zh.get(key), ja.get(key)
        if can_join(chinese, japanese):
            zh.pop(key, None)
            ja.pop(key, None)
        else:
            stats["unconfirmed_id"] += 1
            chinese = japanese = None
        if chinese and japanese:
            stats["trilingual_synsets"] += 1
        result = row(key, "wn:" + key, en, definition, en + forms, chinese, japanese)
        if key in selected:
            yield selected_record(result[0], selected.pop(key))
            stats["selected_concepts"] += 1
        yield result
    if selected:
        raise ValueError(f"Missing selected synsets: {list(selected)[:5]}")

    for code, remaining in (("cow", zh), ("wnja", ja)):
        for key, data in remaining.items():
            if not data[1]:
                stats[code + "_no_definition"] += 1
                continue
            stats[code + "_standalone"] += 1
            yield row(key, code + ":" + key, [], "", [],
                      data if code == "cow" else None, data if code == "wnja" else None)


def indexed(terms):
    return sorted({normalize(word) for word in terms} - {""})
