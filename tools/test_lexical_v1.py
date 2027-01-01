import csv
import gzip
from pathlib import Path
import sqlite3
import tempfile
import unittest

from build_dictionary import create_tables
from lexical_v1 import apply, HEADER, reference
from supplement import fingerprint


class LinkTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "links.tsv.gz"
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)
        self.row = ("名", "河岸", "", "", "", "岸", "")
        self.db.execute("INSERT INTO senses VALUES(1,'wzj:1:1',?,?,?,?,?,?,?)", self.row)
        self.db.execute("INSERT INTO lookup VALUES('岸',1)")
        self.entry = ["wzj:1:1", fingerprint(*self.row), "en", "riverbank", "triangle",
                      "cc:12,jm:172:1", "0.91,0.88,0.87,0"]

    def replay(self, *rows):
        with gzip.open(self.path, "wt", encoding="utf-8", newline="") as f:
            csv.writer(f, delimiter="\t").writerows([HEADER, *rows])
        return apply(self.db, self.path)

    def test_only_blank_field_and_provenance_change(self):
        stats = self.replay(self.entry)
        self.assertEqual({"en": 1}, stats["fields"])
        self.assertEqual(("名 · 补译", "河岸", "riverbank", "岸"),
                         self.db.execute("SELECT label,zh,en,ja FROM senses").fetchone())
        self.assertEqual([("岸", 1)], self.db.execute("SELECT * FROM lookup").fetchall())
        with self.assertRaises(ValueError):
            self.replay(self.entry)

    def test_reject_drift_before_changes(self):
        with self.assertRaises(ValueError):
            self.replay(self.entry, self.entry)
        for index, bad in enumerate(["x", "000", "ja", "漢字", "auto", "wzj:1:1,jm:1", "nan,0,0,0"]):
            row = self.entry.copy()
            row[index] = bad
            with self.assertRaises(ValueError):
                self.replay(row)
        self.assertEqual("", self.db.execute("SELECT en FROM senses").fetchone()[0])

    def test_translate_only_whole_references(self):
        self.assertEqual("dish 的复数形式", reference("wje:1", "", "dishes", '"dish" の複数形。'))
        self.assertEqual("「含糊」の異体表記", reference("cc:2", "含胡", "variant of 含糊[han2 hu5]", ""))
        self.assertEqual("traditional Japanese form of 発音", reference("wzj:3", "発音的舊字體形式", "", "發音"))
        self.assertIsNone(reference("cc:4", "鬫", "variant of 闞|阚[kan4] / to roar", ""))
        self.assertIsNone(reference("wje:5", "", "banks", "bankの複数形。別の意味もある。"))


class TableTest(unittest.TestCase):
    def test_require_single_sense_and_preserve_existing_lists(self):
        from parallel_terms import apply as append
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        create_tables(db)
        db.execute("INSERT INTO senses VALUES(1,'core','名','银行','','bank','','銀行','')")
        db.execute("INSERT INTO lookup VALUES('bank',1)")
        stats = append(db, [(42, 1, "bank", ["河岸"], ["川岸"]),
                            (43, 1, "bank", ["河岸", "银行"], ["川岸"]),
                            (44, 1, "bank", ["河岸"], ["川岸"])])
        self.assertEqual(1, stats["added"])
        self.assertEqual([("bank", 1), ("川岸", 2), ("河岸", 2)],
                         db.execute("SELECT * FROM lookup ORDER BY term").fetchall())


class ErrataTest(unittest.TestCase):
    def test_remove_only_wrong_links_and_stop_on_stale_fingerprint(self):
        import errata_v1
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        create_tables(db)
        old = ("名", "植物", "", "plant", "", "工場", "")
        db.execute("INSERT INTO senses VALUES(1,'plant:industrial',?,?,?,?,?,?,?)", old)
        db.executemany("INSERT INTO lookup VALUES(?,1)", [("plant",), ("植物",)])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "errata.tsv"
            with path.open("w", encoding="utf-8", newline="") as file:
                csv.writer(file, delimiter="\t").writerows([
                    "id fingerprint zh en ja retire".split(),
                    ["plant:industrial", fingerprint(*old), "工厂", "-", "-", "植物"]])
            self.assertEqual(1, errata_v1.apply(db, path)["removed"])
            self.assertEqual([("plant",), ("工厂",)], db.execute("SELECT term FROM lookup ORDER BY term").fetchall())
            with self.assertRaisesRegex(ValueError, "stale"):
                errata_v1.apply(db, path)
