from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from build_dictionary import create_tables
import fixed_core as core
from supplement import fingerprint


class FixedCoreTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)
        self.original = ("熟语", "", "", "", "", "引けを取る", "負ける。劣る。")
        self.db.execute("INSERT INTO senses VALUES(1,'wjj:1',?,?,?,?,?,?,?)", self.original)
        self.db.execute("INSERT INTO lookup VALUES('引けを取る',1)")
        self.row = dict(id="wjj:1", fingerprint=fingerprint(*self.original), zh="不如、逊色于",
                        en="to be inferior to", ja="", method="expression")
        self.proof = {"wjj:1": {"gloss": self.original[-1]}}

    def fill(self, *rows):
        return core.fill(self.db, rows, self.proof, str)

    def test_two_blank_fields_count_once_and_keep_original_index(self):
        stats = self.fill(self.row)
        self.assertEqual((1, {"en": 1, "zh": 1}), (stats["added"], stats["fields"]))
        self.assertEqual(self.db.execute("SELECT zh,en,ja,kana FROM senses").fetchall(),
                         [(self.row["zh"], self.row["en"], *self.original[-2:])])
        self.assertEqual(self.db.execute("SELECT * FROM lookup").fetchall(), [("引けを取る", 1)])

    def test_bad_updates_rejected_before_writing(self):
        for changes in [dict(en=""), dict(ja="別の言葉"), dict(zh="待译"), dict(zh="English"),
                        dict(fingerprint="stale"), dict(id="wd:Q1"), dict(method="guess")]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.fill(dict(self.row, **changes))
        with self.assertRaises(ValueError):
            self.fill(self.row, self.row)
        self.assertEqual(self.db.execute("SELECT zh,en FROM senses").fetchone(), ("", ""))

    def test_same_count_different_ids_and_out_of_scope(self):
        with patch.object(core, "SIZE", 1):
            with self.assertRaisesRegex(ValueError, "inventory"):
                core.inventory(self.db)
        with patch.object(core, "SIZE", 0), self.assertRaises(ValueError):
            self.fill(self.row)

    def test_do_not_reuse_another_meaning_or_trust_a_url(self):
        self.proof["wjj:1"]["gloss"] = "勝つ。"
        with self.assertRaisesRegex(ValueError, "expression"):
            self.fill(self.row)
        self.proof["wjj:1"] = {"wiki": [["zh@123", "引けを取る", "ja", "a" * 64, "赢得胜利"]]}
        with self.assertRaisesRegex(ValueError, "excerpts"):
            self.fill(dict(self.row, method="parallel"))

    def test_source_must_match_the_whole_riddle_ending(self):
        old = ("谚语", "谜面", "谜面 —— 明摆着", "", "", "", "")
        row = dict(self.row, id="wzz:1", method="tail", zh="", ja="明らかだ", en="obvious")
        proof = {"wiki": [["zh@123", "谜面", "zh", "a" * 64, old[2]]], "tail": "明摆着"}
        core.check_source(self.db, str, row, old, proof)
        with self.assertRaisesRegex(ValueError, "ending"):
            core.check_source(self.db, str, row, old, dict(proof, tail="摆着"))

    def test_queue_keeps_both_missing_columns_and_excludes_later_additions(self):
        self.db.execute("INSERT INTO senses VALUES(?, 'wd:Q1',?,?,?,?,?,?,?)",
                        (core.SIZE + 1, *self.original))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "queue.tsv"
            self.assertEqual(core.export_queue(self.db, path), {1: 1})
            self.assertIn("zh+en", path.read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                core.export_queue(self.db, path)
        self.assertEqual(core.priority("cc:1", "", "(coll.) a tiny bit"), 0)
        self.assertEqual(core.priority("wje:1", "", "make ends meet"), 2)

    def test_different_meanings_of_the_same_phrase_are_not_collapsed(self):
        changes = list(core.completions())
        indexed = {r["id"]: r for r in changes}
        self.assertEqual(len(indexed), len(changes))
        self.assertIn("一点也不", indexed["wje:86630:1"]["zh"])
        self.assertIn("别客气", indexed["wje:86630:2"]["zh"])
        self.assertIn("deliberately", indexed["wjj:110443:1"]["en"])
        self.assertIn("inadvertently", indexed["wjj:110443:2"]["en"])
        self.assertIn("固執", indexed["wzz:110031:1"]["ja"])
        self.assertIn("待つ", indexed["wzz:110031:2"]["ja"])
        self.assertIn("ambush", indexed["wzz:110031:3"]["en"])

    def test_cross_check_requires_both_source_languages(self):
        old = ("词语", "苹果", "", "", "", "林檎", "")
        row = dict(self.row, id="wzj:1", zh="", en="apple", method="cross")
        left, right = ["cc:1", 0, "苹果", "apple"], ["jm:1", 2, "林檎", "apple"]
        core.check_source(self.db, str, row, old, {"paths": [left, right]})
        for invalid in (left, ["cc:2", 0, "苹果", "apple"], ["jm:1", 2, "林檎", "pear"]):
            with self.assertRaises(ValueError):
                core.check_source(self.db, str, row, old, {"paths": [left, invalid]})

    def test_original_coverage_cannot_be_replaced_with_names(self):
        whole = dict(original=dict(records=core.SIZE, complete=core.BEFORE - 1),
                     names=dict(added=core.EXISTING_NAMES), expressions=core.EXISTING_EXPRESSIONS,
                     added=1, fields={"ja": 1}, methods={"triangle": 1})
        fixed = dict(records=core.SIZE, complete=core.BEFORE + 1, before=core.BEFORE,
                     ids=core.IDS, added=1, fields={"zh": 1, "en": 1}, methods={"expression": 1},
                     remaining=core.SIZE - core.BEFORE - 1, missing={"en": core.SIZE - core.BEFORE - 1})
        extras = whole["names"]["added"] + whole["expressions"]
        total = core.SIZE + extras
        complete = fixed["complete"] + extras
        core.validate_totals(total, complete, dict(fixed=fixed, whole=whole))
        with self.assertRaises(ValueError):
            core.validate_totals(total + 1, complete + 1, dict(
                fixed=fixed, whole=dict(whole, names=dict(added=core.EXISTING_NAMES + 1))))
        with self.assertRaises(ValueError):
            core.validate_totals(total, complete, dict(fixed=dict(fixed, complete=total), whole=whole))
