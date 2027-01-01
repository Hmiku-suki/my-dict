"""Small, network-free tests for filling missing fields. No licensed dump required."""
import csv
import gzip
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bridge import Simplify, ambiguous_synsets, complete, triangle
from build_dictionary import create_tables
from fill_gaps import apply, editorial, gaps
from institutions import institution
from parallel_titles import japanese_names
from reconcile import agree, compatible, rerank
from web_terms import entities, translation_tables


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)

    def add(self, *records):
        self.db.executemany("INSERT INTO senses(id,zh,en,ja,label,pinyin,ipa,kana) VALUES(?,?,?,?,'','','','')",
                            records)

    def test_only_empty_fields_and_only_new_search_keys(self):
        self.add(("cc:1", "接收", "receive", ""), ("cc:2", "收到", "receive", ""),
                 ("wzz:3", "收", "", ""))
        self.db.execute("INSERT INTO lookup VALUES('うけとる',1)")
        report = csv.writer(StringIO())
        stats = apply(self.db, {"cc:2": ("ja", "受け取る、うけとる", "aligned", "jm:4")}, report)
        self.assertEqual(1, stats["new_keys"])
        self.assertEqual([("うけとる", 1), ("受け取る", 2)], list(self.db.execute("SELECT * FROM lookup ORDER BY sense")))
        self.assertEqual({"zh": 0, "ja": 1, "en": 0}, dict(gaps(self.db)))
        for wid, field in (("cc:2", "ja"), ("wzz:3", "ja"), ("cc:1", "zh")):
            with self.assertRaises(ValueError):
                apply(self.db, {wid: (field, "错误", "test", "")}, report)

    def test_intersect_synonyms_never_join_unrelated_senses(self):
        self.add(("cc:1", "河岸", "bank", ""), ("cc:2", "岸边", "bank", ""))
        tables = [(1, 1, "bank", ["河岸"], ["岸辺", "川岸"]), (2, 1, "bank", ["河岸"], ["川岸"])]
        disputed = set()
        self.assertEqual([("cc:1", "ja", "川岸", "we:1:1")],
                         list(complete(self.db, Simplify(self.db), tables, [], disputed)))
        tables.append((3, 1, "bank", ["河岸"], ["銀行"]))
        self.assertEqual([], list(complete(self.db, Simplify(self.db), tables, [], disputed)))
        self.assertEqual({"cc:1"}, disputed)

    def test_closed_cycle_requires_all_three_edges_and_unique_result(self):
        self.add(("cc:1", "河岸", "bank", ""), ("jm:2", "", "bank", "川岸【かわぎし】"))
        def matches():
            return [row[2] for row in triangle(self.db, Simplify(self.db), set()) if row[0] == "cc:1"]
        self.assertEqual([], matches())
        self.add(("wzj:3", "河岸", "", "川岸"))
        self.assertEqual(["川岸"], matches())
        self.add(("wzj:4", "河岸", "", "岸辺"), ("jm:5", "", "bank", "岸辺"))
        self.assertEqual([], matches())

    def test_revision_does_not_cross_another_sense_or_a_criticized_gloss(self):
        lookup = {(42, "味", "あじ", "taste / flavor"): {("滋味",)}}
        current = [("jm:42:1", "味【あじ】", "taste / flavor / flavour", "no_unique_match")]
        inventory = [(1, *current[0][:3])]
        self.assertEqual(("滋味", "edition"), rerank(lookup, {}, current, inventory)["jm:42:1"])
        for flags in ({"taste"}, {""}):
            self.assertFalse(rerank(lookup, {42: flags}, current, inventory))
        inventory.append((2, "jm:42:2", "味【あじ】", "taste / flavor"))
        self.assertFalse(rerank(lookup, {}, current, inventory))
        self.assertFalse(compatible("weak / frail", "weak / frail / unskilled"))
        self.assertFalse(compatible("to do / not to proceed", "to do / to proceed"))
        self.assertFalse(agree([("味道",), ("意义",)]))
        self.assertEqual("滋味", agree([("滋味",), ("味道", "滋味"), ("意义",)]))

    def test_repeated_word_pair_does_not_disambiguate_two_synsets(self):
        self.add(("wn:1", "", "pick", "ピック"), ("wn:2", "拨片", "pick", "ピック"),
                 ("wn:3", "", "pick", "選択"))
        self.assertEqual({"wn:1"}, ambiguous_synsets(self.db, Simplify(self.db)))

    def test_changed_handwritten_sense_requires_review(self):
        with patch("fill_gaps.corrections", side_effect=lambda name: {"jm:1": ("bad", "词典")}):
            with self.assertRaises(ValueError):
                editorial([("jm:1", "辞書", "dictionary", "")])
            with self.assertRaises(ValueError):
                editorial([])

    def test_translation_lists_need_the_same_sense_and_section(self):
        row = dict(word="bank", lang_code="en", senses=[{}, {}], translations=[
            dict(lang_code="zh", word="银行", sense="finance"),
            dict(lang_code="ja", word="川岸", sense="river"),
            dict(lang_code="ja", word="銀行", sense="finance", tags=["archaic"])])
        dest = self.path / "enwiktionary-en.gz"
        def parse():
            dest.write_bytes(gzip.compress(json.dumps(row).encode()))
            return list(translation_tables(self.path))
        self.assertFalse(parse())
        del row["translations"][2]["tags"]
        self.assertEqual([(1, 1, "bank", ["银行"], ["銀行"])], parse())
        row["senses"][0]["translations"] = [row["translations"].pop()]
        self.assertFalse(parse())

    def test_dump_ignores_non_articles_disambiguation_and_section_redirects(self):
        for kind, data in {
            "page": "(1,0,'川岸',0,\n(2,0,'曖昧',0,\n(3,0,'別称',1,\n(4,0,'一部',1,",
            "page_props": "(1,'wikibase_item','Q1',\n(2,'wikibase_item','Q2',\n(2,'disambiguation',",
            "redirect": "(3,0,'川岸','',''),\n(4,0,'川岸','','fragment'),",
            "langlinks": "(1,'en','Riverbank'),\n(1,'zh','河岸'),\n(2,'en','Bank'),\n(2,'zh','银行'),",
        }.items():
            (self.path / f"jawiki-20261201-{kind}.sql.gz").write_bytes(gzip.compress(data.encode()))
        self.assertEqual([("Q1", "河岸", "Riverbank", "川岸", ["別称"])], list(entities(self.path)))

    def test_ambiguous_title_or_wrong_organization_type(self):
        records = [("jm:512:1", "青空", "Blue Sky (film)", "")]
        values = [("Q1", "蓝天", "Blue Sky (film)", "青空", [])]
        self.assertTrue(japanese_names(records, values, str))
        self.assertFalse(japanese_names(records, [("Q2", "蓝天", "Blue Sky (novel)", "青空", [])], str))
        values.append(("Q3", "青天", "Blue Sky (film)", "青空", []))
        self.assertFalse(japanese_names(records, values, str))
        self.assertIsNone(institution("青空大学", "Blue Sky (film)", str))
        self.assertEqual("亚洲大学", institution("亜細亜大学", "Asia University", str))
