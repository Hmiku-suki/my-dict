"""Reproduce the frequency holdout without reading any dictionary or search results."""
import hashlib
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {"zh": "zh_cn.freq", "en": "en.freq", "ja": "ja16.freq"}
RULES = {"zh": r"[一-鿿]{1,}", "en": r"[a-z]+(?:'[a-z]+)?", "ja": r"[一-鿿ぁ-ゖァ-ヺー]+"}


NOISE = {
    "zh": {"琌", "硂", "璶"},
    "en": set("ain aren couldn d didn doesn don hasn haven isn l lt o s shouldn t wasn weren wouldn y".split()),
}


def sample(lang, path, limit=1000):
    seen = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.rsplit(" ", 1)[0]
        if word in NOISE.get(lang, ()) or not re.fullmatch(RULES[lang], word):
            continue
        if lang == "ja" and (len(word) == 1 or re.fullmatch(r"[ぁ-ゖ]{2}", word)):
            continue  # isolated particles, syllables and many tokenization fragments
        key = unicodedata.normalize("NFKC", word).lower().replace("'", "")
        key = "".join(chr(ord(c)-96) if "ァ" <= c <= "ヶ" else c for c in key)
        if key not in seen:
            yield word
            seen.add(key)
        if len(seen) == limit:
            return


if __name__ == "__main__":
    for lang, name in SOURCES.items():
        file = ROOT / "build/sources" / name
        terms = list(sample(lang, file))
        assert len(terms) == 1000
        print(name, hashlib.sha256(file.read_bytes()).hexdigest())
        test = ROOT / "data/eval" / (lang + ".tsv")
        if test.exists():
            assert terms == [s.split("\t")[0] for s in test.read_text(encoding="utf-8").splitlines()]
        extra = ROOT / "data/eval" / ("extra-" + lang + ".tsv")
        if extra.exists():
            assert list(sample(lang, file, 2000))[1004::10] == [
                r.split("\t")[0] for r in extra.read_text(encoding="utf-8").splitlines()]
        for n in range(0, len(terms), 20):
            print(n, " ".join(terms[n:n+20]))
