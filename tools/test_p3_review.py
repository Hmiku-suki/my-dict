import json
import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from build_dictionary import create_tables
import p3_review as p3
from supplement import fingerprint


class P3ReviewTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)
        original = ("名词", "", "", "bank", "sloping land beside a river", "", "")
        self.db.execute("INSERT INTO senses VALUES(1,'wn:1',?,?,?,?,?,?,?)",
                        ("名词 · 参考补译", "河岸", "", *original[3:5], "川岸", ""))
        self.db.commit()
        self.changes = {"wn:1": dict(id="wn:1", fingerprint=fingerprint(*original),
                                     zh="河岸", en="", ja="川岸", method="expression")}
        self.sources = [dict(id="wn:1", evidence=json.dumps({"subject": "sci"})),
                        dict(id="wn:2", evidence="{}")]

    def draw(self):
        return p3.draw(self.db, self.sources, self.changes, 20)

    def test_include_original_definition_hide_group_and_ignore_old_rows(self):
        pop, ids, cards = self.draw()
        self.assertEqual(sum(pop.values()), 1)
        code, = ids
        self.assertEqual(cards[code], (code, "川岸", "", "bank", "河岸", "sloping land beside a river"))
        self.assertEqual(self.draw(), (pop, ids, cards))
        with patch.object(p3.core, "SIZE", 0), self.assertRaises(ValueError):
            self.draw()

    def test_draw_corrected_meaning_but_validate_original_fingerprint(self):
        orig = ("名词", "头孢拉定", "", "cefadroxil", "", "", "")
        self.db.execute("INSERT INTO senses VALUES(2,'wze:2',?,?,?,?,?,?,?)",
                        ("名词 · 参考补译", "头孢羟氨苄", "", "cefadroxil", "", "セファドロキシル", ""))
        change = dict(id="wze:2", fingerprint=fingerprint(*orig), zh="", en="", ja="セファドロキシル",
                      method="expression")
        note = dict(id="wze:2", fingerprint=change["fingerprint"], field="zh", before=orig[1],
                    after="头孢羟氨苄", references="https://rxnav.nlm.nih.gov/REST/rxcui.json?name=cefadroxil",
                    reason="不同药物")
        inputs = (self.db, [dict(id="wze:2", evidence=json.dumps(dict(subject="med")))], {"wze:2": change})
        _, _, cards = p3.draw(*inputs, corrections=[note])
        self.assertEqual(next(iter(cards.values()))[4], note["after"])
        with self.assertRaises(ValueError):
            p3.draw(*inputs, corrections=[dict(note, after="头孢菌素")])

    def test_check_original_and_accepted_sides(self):
        for column in ("ipa", "zh"):
            with self.db:
                self.db.execute("UPDATE senses SET " + column + "='changed'")
                with self.assertRaises(ValueError):
                    self.draw()
                self.db.rollback()

    def test_unsettled_rows_stay_in_denominator(self):
        pop, ids, _ = self.draw()
        code, = ids
        for b in ("", "错义", "待定"):
            result = p3.audit(pop, ids, {code: "正确"}, {code: b})
            self.assertNotIn("weighted_accuracy", result)
            self.assertEqual((1, 0, [code]), (result["sample"], result["both_correct"], result["flagged"]))

    def test_prior_reviews_excluded_before_sampling_even_when_withdrawn(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prior.tsv"
            path.write_text("id\tsubject\ta\tb\taction\nwn:1\t医学\t错义\t正确\t撤回\n", encoding="utf-8")
            seen = p3.exclusions([path])
            with self.assertRaisesRegex(ValueError, "Empty sample"):
                p3.draw(self.db, self.sources, self.changes, exclude=seen)
            with self.assertRaisesRegex(ValueError, "repeated audit"):
                p3.exclusions([path, path])

    def test_suspect_language_is_a_review_hint(self):
        changes = {"a": {"ja": "人口の少ない地域の雑貨店"}, "b": {"ja": "農林水産省"},
                   "c": {"ja": "人烟稀少地区的乡村杂货店"}, "d": {"ja": "深圳証券取引所"}}
        warnings = list(p3.script_warnings(changes))
        self.assertEqual(warnings, [("c", "乡杂货", changes["c"]["ja"])])
