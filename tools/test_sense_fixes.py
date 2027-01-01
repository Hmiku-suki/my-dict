"""Regression checks for model-assisted review. These do not grade translation accuracy."""
import csv
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from build_dictionary import ROOT, create_tables
from sense_fixes import Fix, HEADER, apply, load
from supplement import fingerprint


class ReviewDataTest(unittest.TestCase):
    def test_model_review_covers_every_previously_flagged_id(self):
        with (ROOT / "data/jm-zh-v09.tsv").open(encoding="utf-8") as stream:
            backlog = {r["id"] for r in csv.DictReader(stream, delimiter="\t")
                       if r["method"] in {"tentative", "disputed"}}
        fixes = load()
        self.assertEqual(260, len(backlog))
        self.assertEqual(backlog, {w for w, f in fixes.items() if f.method != "contrast"})
        self.assertEqual(611, len(set(fixes) - backlog))
        self.assertEqual(19, sum(f.method == "pending" for f in fixes.values()))
        self.assertEqual(36, sum(f.method == "literal" for f in fixes.values()))
        self.assertEqual(20, sum(bool(f.en) for f in fixes.values()))

    def test_source_mismatches_and_specialist_senses(self):
        fixes = load()
        self.assertEqual("legislature", fixes["jm:1551860:1"].en)
        self.assertIn("pedophobia", fixes["jm:2873197:1"].en)
        self.assertIn("Human Rights Committee", fixes["jm:2427640:1"].en)
        self.assertNotIn("Council", fixes["jm:2427640:1"].en)
        self.assertIn("Aṅguttara", fixes["jm:5743386:1"].en)
        self.assertEqual("2-羟基异丁酸", fixes["jm:2855404:1"].zh)
        self.assertIn("公共汽车", fixes["jm:1098390:1"].zh)
        self.assertIn("总线", fixes["jm:1098390:2"].zh)
        self.assertIn("面糊", fixes["jm:2072830:2"].zh)
        self.assertIn("倾斜", fixes["jm:1100130:5"].zh)

    def test_unverified_film_identity_stays_explicit(self):
        fixes = load()
        self.assertIn("存疑", fixes["jm:5037017:1"].zh)
        self.assertEqual("wikidata", fixes["jm:5001040:1"].method)
        self.assertIn("@", fixes["jm:5001040:1"].evidence)

    def test_malformed_patches(self):
        row = "jm:1:1\t" + "a"*24 + "\t桥梁\t-\tcontrast\tjm:1:1\t领域区分\t-\n"
        with TemporaryDirectory() as folder:
            file = Path(folder) / "test.tsv"
            for bad in ["", row * 2, row.replace("桥梁", "桥梁（存疑）"),
                        row.replace("contrast", "wikidata"), row.replace("桥梁", "桥梁（暂译）"),
                        row.replace("contrast", "official"), row.replace("领域区分", "")]:
                file.write_text("\t".join(HEADER) + "\n" + bad, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load(file)


class ReviewPostingTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)
        self.fields = ("名", "银行", "", "bank", "", "バンク", "")
        self.db.executemany("INSERT INTO senses VALUES(?,?,?,?,?,?,?,?,?)", [
            (1, "jm:1:1", *self.fields), (2, "jm:1:2", *self.fields)])
        self.db.executemany("INSERT INTO lookup VALUES(?,?)", [
            ("银行", 1), ("银行", 2), ("bank", 1), ("bank", 2),
            ("ばんく", 1), ("转弯", 2)])
        self.fix = Fix(fingerprint(*self.fields), "转弯、飞机倾斜", "banking",
                       "contrast", "jm:1:1", "测试用例", ("银行",))
        self.db.commit()

    def test_replaces_only_sense_specific_aliases_and_respects_transaction(self):
        with patch("sense_fixes.load", return_value={"jm:1:1": self.fix}):
            stats = apply(self.db)
            self.assertEqual(2, stats["added_postings"])
            self.assertEqual(2, stats["removed_postings"])
            self.assertEqual({("银行", 2), ("bank", 2), ("ばんく", 1), ("转弯", 2),
                              ("飞机倾斜", 1), ("banking", 1)},
                             set(self.db.execute("SELECT * FROM lookup")))
            with self.assertRaisesRegex(ValueError, "Sense changed"):
                apply(self.db)
            self.db.rollback()
            self.assertEqual(2, self.db.execute("SELECT count(*) FROM senses WHERE zh='银行'").fetchone()[0])

    def test_any_stale_field_fails_before_writing(self):
        for column in ("label", "zh", "pinyin", "en", "ipa", "ja", "kana"):
            with self.subTest(column=column):
                self.db.execute(f"UPDATE senses SET {column}='变' WHERE ordinal=2")
                before = self.db.total_changes
                with patch("sense_fixes.load", return_value={"jm:1:1": self.fix, "jm:1:2": self.fix}):
                    with self.assertRaisesRegex(ValueError, "jm:1:2"):
                        apply(self.db)
                self.assertEqual(before, self.db.total_changes)
                self.db.rollback()

    def test_protects_japanese_and_unrelated_keys(self):
        self.db.execute("UPDATE senses SET ja='银行【ぎんこう】' WHERE ordinal=1")
        sig = fingerprint(*self.fields[:-2], "银行【ぎんこう】", "")
        for term in ("银行", "别名", "bank"):
            fix = replace(self.fix, fingerprint=sig, retire=(term,))
            with patch("sense_fixes.load", return_value={"jm:1:1": fix}):
                with self.assertRaisesRegex(ValueError, "obsolete Chinese"):
                    apply(self.db)

    def test_no_new_reverse_keys_for_provisional_material(self):
        for method in ("literal", "pending", "description"):
            fix = replace(self.fix, en="", method=method)
            with patch("sense_fixes.load", return_value={"jm:1:1": fix}):
                self.assertEqual(0, apply(self.db)["added_postings"])
            self.db.rollback()


if __name__ == "__main__":
    unittest.main()
