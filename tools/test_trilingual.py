"""Small offline checks for joining and rejecting individual translation candidates."""
from collections import Counter
from contextlib import closing
from pathlib import Path
from io import BytesIO
import gzip
import json
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from align import anchors, augment
from build_dictionary import create_tables
from build_lexicons import LOCK, fetch
from jitendex import forms, paired, resolve
from wikidata_names import add_names, match, names
from wiki_lexicon import translation_groups


def row(lang, glosses):
    senses = [{"data": {"content": "sense"}, "style": {"index": i}, "content": [
        {"data": {"content": "glossary"}, "content": [{"content": word} for word in words]},
        {"data": {"content": "example"}, "content": "do not import examples"}]}
        for i, words in enumerate(glosses)]
    return ["行く", "いく", "", "", 0, [{"lang": lang, "content": senses}], 12, ""]


class AlignTest(unittest.TestCase):
    def test_reviewing_a_new_jmdict_keeps_the_locked_translation_edition(self):
        sources = json.loads(LOCK.read_text(encoding="utf-8"))
        responses = {
            "cedict.gz": gzip.compress(b"#! date=2026-06-01\n"),
            "JMdict_e.gz": gzip.compress(b"<!-- JMdict created: 2026-06-02 -->\n"),
        }
        edition = sources["jitendex-en.zip"]["version"]
        values = [BytesIO(responses.get(key, b"other")) for key in sources]
        with TemporaryDirectory() as folder, patch("urllib.request.urlopen", side_effect=values):
            fetch(Path(folder), sources, True)
            self.assertEqual(sources["JMdict_e.gz"]["version"], "2026-06-02")
            self.assertEqual(sources["jitendex-en.zip"]["version"], edition)

    def test_paired_editions_do_not_shift_meanings(self):
        left = row("en", [["to go", "to move"], ["to proceed"]])
        right = row("zh", [["去", "走"], ["进行"]])
        self.assertEqual(list(paired(left, right)), [
            ("to go / to move", ("去", "走")), ("to proceed", ("进行",))])
        self.assertEqual(list(paired(left, row("zh", [["去"]]))), [])
        right[5][0]["content"].reverse()
        self.assertEqual(list(paired(left, right)), [])
        right[6] += 1
        with self.assertRaises(ValueError):
            list(paired(left, right))

    def test_dont_infer_from_missing_or_malformed_text(self):
        for value in ("待核", "a translation", "<a>词</a>", {"content": "词"}, "参见词条"):
            self.assertEqual(list(paired(row("en", [["word"]]), row("zh", [[value]]))), [])

    def test_require_full_english_and_permitted_reading(self):
        written = "味【あじ】；味わい【あじわい】"
        self.assertEqual(list(forms(written)), [("味", "あじ"), ("味わい", "あじわい")])
        table = {(1, "味", "あじ", "taste / flavor"): {("味道", "滋味")},
                 (1, "味わい", "あじわい", "taste / flavor"): {("味道", "风味")}}
        self.assertEqual(resolve(table, 1, written, "taste / flavor"), "味道")
        self.assertEqual(resolve(table, 1, written, "taste"), "")
        self.assertEqual(resolve(table, 1, "味【あじわい】", "taste / flavor"), "")
        self.assertEqual(resolve(table, 2, written, "taste / flavor"), "")
        table[(1, "味", "あじ", "taste / flavor")] = {("品味",)}
        self.assertEqual(resolve(table, 1, written, "taste / flavor"), "")

    def test_wiki_needs_same_sense_and_unique_translation(self):
        item = dict(lang_code="zh", word="银行", pos="noun", senses=[{}, {}], translations=[
            dict(lang_code="en", word="bank", sense="finance"),
            dict(lang_code="ja", word="銀行", sense="finance"),
            dict(lang_code="ja", word="川岸", sense="river")])
        [(record, terms)] = translation_groups("zh", 42, item)
        self.assertEqual(("银行", "bank", "銀行"), (record[2], record[4], record[6]))
        self.assertNotIn("川岸", terms)
        item["translations"][-1]["sense"] = "finance"
        self.assertEqual(list(translation_groups("zh", 42, item)), [])
        for tr in item["translations"][:2]:
            tr["sense"] = ""
        self.assertEqual(list(translation_groups("zh", 42, item)), [])

    def test_one_shared_language_is_never_evidence(self):
        data = [("jm:1", "银行", "bank", "銀行【ぎんこう】")]
        table = anchors(data)
        self.assertNotIn(("河岸", "bank", ""), table)
        self.assertNotIn(("银行", "banking", ""), table)
        self.assertEqual(table["银行", "bank", ""], ("銀行", "jm:1"))
        self.assertIsNone(anchors(data + [("jm:2", "银行", "bank", "バンク")])["银行", "bank", ""])

    def test_linking_keeps_original_id_and_does_not_overwrite(self):
        with closing(sqlite3.connect(":memory:")) as db, TemporaryDirectory() as d:
            create_tables(db)
            db.executemany("INSERT INTO senses VALUES(?,?,?,?,'',?,'',?,'')", [
                (1, "jm:1", "", "银行", "bank", "銀行【ぎんこう】"),
                (2, "cc:1", "", "银行／銀行", "bank", ""),
                (3, "cc:2", "", "河岸", "bank", ""),
                (4, "wzj:3", "词 · 古", "银行", "", "銀行")])
            self.assertEqual(augment(db, Path(d) / "links.tsv"), {"ja": 1})
            self.assertEqual(db.execute("SELECT * FROM lookup").fetchall(), [("銀行", 2)])
            self.assertEqual(db.execute("SELECT id,ja FROM senses WHERE ordinal=2").fetchone(), ("cc:1", "銀行"))
            self.assertEqual(augment(db, Path(d) / "links.tsv"), {})

    def test_entity_must_match_both_labels_and_articles(self):
        labels = {"zh": "猎户座", "ja": "オライオン", "en": "Orion"}
        links = {lang + "wiki": {"title": title} for lang, title in labels.items()}
        entry = dict(labels={k: {"value": v} for k, v in labels.items()}, sitelinks=links)
        doc = {"entities": {"Q1": entry}}
        self.assertEqual(list(names(doc)), [("Q1", "オライオン", "Orion", "猎户座")])
        links["jawiki"]["title"] = "別の名前"
        self.assertEqual(list(names(doc)), [])
        table = {("オライオン", "Orion"): ("Q1", "猎户座")}
        self.assertIsNone(match(table, "別の名前", "Orion"))
        self.assertIsNone(match(table, "オライオン", "Orion (aircraft)"))
        self.assertIsNone(match(table, "オライオン", "Orion / other name"))
        self.assertIsNone(match({("ABC", "ABC"): ("Q2", "机构")}, "ＡＢＣ", "ABC"))
        review = [("jm:5000000:1", "オライオン", "Orion", "upstream_review")]
        with patch("wikidata_names.read_names", return_value=table):
            self.assertEqual(add_names(None, review, Counter()), review)


if __name__ == "__main__":
    unittest.main()
