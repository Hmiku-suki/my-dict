import gzip
from pathlib import Path
import sqlite3
import tempfile
import unittest

from build_dictionary import create_tables
from supplement import fingerprint
from whole_coverage import LINK_HEADER, expressions, fill, names, relation, validate_totals


class WholeCoverageTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)
        self.original = ("日→中", "河岸", "", "", "", "川岸", "")
        self.db.execute("INSERT INTO senses VALUES(1,'wzj:900',?,?,?,?,?,?,?)", self.original)
        self.db.execute("INSERT INTO lookup VALUES('川岸',1)")
        self.row = dict(zip(LINK_HEADER.split(), (
            "wzj:900", fingerprint(*self.original), "en", "riverbank", "triangle",
            "kt:en:555:0:1,jm:1100:1", "0.8,1,1,-2,-2,0.8,0.76,0.68,0.1")))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "labels.gz"

    def stage(self, *rows):
        with gzip.open(self.path, "wt", encoding="utf-8") as file:
            file.write("id\tzh\ten\tja\tkeys\n")
            file.writelines(line + "\n" for line in rows)
        return names(self.db, self.path)

    def test_no_back_translation_or_new_posting(self):
        self.assertEqual({"en": 1}, fill(self.db, [self.row])["fields"])
        self.assertEqual(("河岸", "riverbank", "川岸"), self.db.execute(
            "SELECT zh,en,ja FROM senses").fetchone())
        self.assertEqual([("川岸", 1)], self.db.execute("SELECT * FROM lookup").fetchall())
        with self.assertRaises(ValueError):
            fill(self.db, [self.row])

    def test_reject_stale_duplicate_or_unsupported_links(self):
        for update in ({"fingerprint": "old"}, {"field": "ja"}, {"value": "待译"},
                       {"evidence": "wzj:900"}, {"evidence": ""}, {"value": "无"},
                       {"method": "model"}, {"method": "relation"}, {"scores": "nan"},
                       {"evidence": "jm:1:1,jm:1:1"}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                fill(self.db, [dict(self.row, **update)])
        with self.assertRaises(ValueError):
            fill(self.db, [self.row, self.row])
        self.assertEqual("", self.db.execute("SELECT en FROM senses").fetchone()[0])

    def test_reference_needs_whole_gloss(self):
        self.assertEqual("「一口气」の児化形", relation(
            "cc:7", "一口气儿", "erhua variant of 一口氣|一口气[yi1 kou3 qi4]", ""))
        self.assertIsNone(relation("cc:7", "原", "used in 原来[yuan2 lai2] / plain", ""))

    def test_name_shared_writing_counts_once(self):
        result = self.stage("Q123\t東京\tTokyo\t東京\t7")
        self.assertEqual((1, 2), (result["added"], result["keys"]))
        self.assertEqual([("tokyo", 2), ("東京", 2)], self.db.execute(
            "SELECT * FROM lookup WHERE sense=2 ORDER BY term").fetchall())

    def test_everyday_meaning_only_appended_to_new_name(self):
        self.stage("Q123\t五个\tGoka\t五箇\t7")
        path = self.path.parent / "expression.tsv"
        path.write_text("id\tkey\tlabel\tzh\ten\tja\tkana\n"
                        "expr:n001\t五个\t数量\t五个\tfive\t五つ\tいつつ\n", encoding="utf-8")
        self.assertEqual(1, expressions(self.db, path))
        self.assertEqual(2, self.db.execute(
            "SELECT count(*) FROM lookup WHERE term='五个'").fetchone()[0])
        with self.assertRaises(ValueError):
            expressions(self.db, path)

    def test_name_cannot_shadow_old_posting(self):
        with self.assertRaises(ValueError):
            self.stage("Q123\t河岸\tBank\t川岸\t7")

    def test_no_duplicate_keys_between_names(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.stage("Q123\t東京\tTokyo\t東京\t7", "Q456\t东京\tTOKYO\tトーキョー\t7")

    def test_exact_floor_and_disjoint_denominators(self):
        stage = dict(original=dict(records=9000, complete=6000), names=dict(added=1000),
                     added=1000, methods={"joint": 1000}, fields={"en": 1000})
        validate_totals(10000, 8000, stage)
        with self.assertRaises(ValueError):
            validate_totals(10000, 8001, stage)
        with self.assertRaises(ValueError):
            validate_totals(10000, 7999, dict(stage, original=dict(records=9000, complete=5999)))
