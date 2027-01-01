from pathlib import Path
import sqlite3
import tempfile
import unittest

from build_dictionary import create_tables
from search_coverage import compare, backlog, decisions
from search_links import append, fill, records, sources
from supplement import fingerprint


class SearchLinkTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)
        original = ("名", "河岸", "", "", "", "川岸", "")
        self.db.execute("INSERT INTO senses VALUES(1,'wzj:1',?,?,?,?,?,?,?)", original)
        self.db.execute("INSERT INTO lookup VALUES('川岸',1)")
        self.ref = "kt:fr:120:1:3"
        self.index = {self.ref: [["rive", "noun", 1, "bord", "", ["河岸"], ["riverbank"], ["川岸"]]]}
        self.row = dict(id="wzj:1", fingerprint=fingerprint(*original), field="en", value="riverbank",
                        method="table", evidence=self.ref, note="岸边")

    def test_match_both_languages_and_freeze_postings(self):
        self.assertEqual(1, fill(self.db, self.index, [self.row])["added"])
        self.assertEqual(("河岸", "riverbank", "川岸"), self.db.execute("SELECT zh,en,ja FROM senses").fetchone())
        self.assertEqual([("川岸", 1)], self.db.execute("SELECT * FROM lookup").fetchall())
        with self.assertRaises(ValueError):
            fill(self.db, self.index, [self.row])

    def test_reject_mismatch_repeated_blank_or_untraceable(self):
        for change in [dict(method="guess"), dict(field="zh"), dict(value="bank"), dict(value=""),
                       dict(evidence="Q321"), dict(evidence="wzj:1"), dict(evidence=self.ref + "," + self.ref),
                       dict(fingerprint="stale"), dict(note="")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                fill(self.db, self.index, [dict(self.row, **change)])
        with self.assertRaises(ValueError):
            fill(self.db, self.index, [self.row, self.row])
        self.index[self.ref][0][7] = ["銀行"]
        with self.assertRaises(ValueError):
            fill(self.db, self.index, [self.row])
        self.assertEqual("", self.db.execute("SELECT en FROM senses").fetchone()[0])

    def test_two_missing_fields_require_a_complete_pair(self):
        original = ("名", "", "", "elk", "", "", "")
        self.db.execute("INSERT INTO senses VALUES(2,'wn:1',?,?,?,?,?,?,?)", original)
        zh = dict(self.row, id="wn:1", fingerprint=fingerprint(*original), field="zh", value="驼鹿",
                  method="review", evidence="Q42")
        ja = dict(zh, field="ja", value="ヘラジカ")
        index = {"Q42": [["驼鹿", "Elk", "ヘラジカ"]]}
        with self.assertRaises(ValueError):
            fill(self.db, index, [zh])
        self.assertEqual({"zh": 1, "ja": 1}, fill(self.db, index, [zh, ja])["fields"])

    def test_new_keys_must_be_literal_and_unoccupied(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cards.tsv"
            for term in ("川岸", "无关", "河岸"):
                path.write_text("id\tkind\tzh\ten\tja\tkana\tkeys\tevidence\n"
                                f"expr:s0001\t日常口语\t河岸\tbank\t川岸\tかわぎし\t{term}\twzj:1\n", encoding="utf-8")
                if term == "河岸":
                    self.assertEqual(1, append(self.db, {}, path)["keys"])
                else:
                    with self.assertRaises(ValueError):
                        append(self.db, {}, path)

    def test_audit_population_and_external_evidence(self):
        index = sources()
        cases = list(backlog())
        self.assertEqual(13691, len({r["id"] for r in cases}))
        self.assertEqual(12083, len({r["head"] for r in cases}))
        self.assertEqual(len(cases), sum(decisions().values()))
        for row in cases + list(records()):
            for col in ("source", "left", "right", "evidence"):
                for ref in row.get(col, "").split(","):
                    if ref.startswith(("Q", "kt:", "we:", "kj:", "kz:")):
                        self.assertIn(ref, index)

    def test_no_miss_is_hidden_by_an_unrelated_gain(self):
        a, b = ("en", "cold"), ("zh", "冷")
        delta = compare({a: "miss", b: "full"}, {a: "full", b: "partial"})
        self.assertEqual(1, delta["zh"]["full->partial"])
        self.assertEqual(1, delta["en"]["miss->full"])
        with self.assertRaises(ValueError):
            compare({a: "miss"}, {b: "miss"})
