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

    def test_local_wordnet_citations_use_original_lemmas_and_index(self):
        originals = {
            "cow:8-n": ("名词", "今年、本年", "现在这一年", "", "", "", ""),
            "wnja:8-n": ("名词", "", "", "", "", "ことし、今年", "今の年"),
        }
        changes = []
        evidence = {}
        for n, (wid, old) in enumerate(originals.items()):
            self.db.execute("INSERT INTO senses VALUES(?,?,?,?,?,?,?,?,?)", (n + 2, wid, *old))
            changes.append(dict(id=wid, fingerprint=fingerprint(*old), zh="今年" if n else "",
                                en="this year", ja="" if n else "今年", method="expression"))
            evidence[wid] = dict(gloss=old[6 if n else 2], peer=list(originals)[1 - n])
        for bad in (dict(peer="wnja:1-n"), dict(peer="cow:8-n"), dict(gloss="明年")):
            altered = dict(evidence)
            altered["cow:8-n"] = dict(evidence["cow:8-n"], **bad)
            with self.assertRaises(ValueError):
                core.fill(self.db, changes, altered, str)
        with self.assertRaisesRegex(ValueError, "lemma"):
            core.fill(self.db, [dict(changes[0], ja="来年"), changes[1]], evidence, str)
        core.fill(self.db, changes, evidence, str)
        with patch.object(core, "completions", return_value=changes):
            self.assertEqual(core.query_targets(self.db),
                             {("zh", "今年"): {"cow:8-n"}, ("ja", "ことし"): {"wnja:8-n"}})

    def test_indexed_wiktionary_gloss_is_protected(self):
        old = ("名词", "财会", "", "", "", "財務会計", "")
        self.db.execute("INSERT INTO senses VALUES(2,'wjz:2',?,?,?,?,?,?,?)", old)
        self.db.execute("INSERT INTO lookup VALUES('財務会計',2)")
        wid = "wjz:2"
        ref = "https://ja.wiktionary.org/wiki/財務"
        row = dict(id=wid, fingerprint=fingerprint(*old), zh="", en="finance and accounting", ja="",
                   method="expression")
        evidence = {wid: dict(gloss=old[5], references=[ref])}
        note = dict(id=wid, fingerprint=row["fingerprint"], field="ja", before=old[5], after="財務と会計",
                    references=ref, reason="区分财会和财务会计")
        with self.assertRaisesRegex(ValueError, "reverse lookup"):
            core.fill(self.db, [row], evidence, str, [note])
        self.assertEqual(self.db.execute("SELECT en,ja FROM senses WHERE ordinal=2").fetchone(), ("", old[5]))

    def test_taxonomy_distinguishes_species_and_genus(self):
        row = {"id": "wn:01-n"}
        proof = dict(taxonomy=["Panthera", "genus", "Mammalia", 9681],
                     references=["https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id=9681"])
        core.check_taxonomy(row, "Panthera, genus Panthera", proof)
        for words in ("Panthera leo", "Panthera, family Panthera", "genus Pantherax"):
            with self.assertRaises(ValueError):
                core.check_taxonomy(row, words, proof)
        with self.assertRaises(ValueError):
            core.check_taxonomy(row, "genus Panthera", dict(proof, references=[]))

    def test_cedict_gloss_must_not_change_english_search_terms(self):
        old = ("中英", "和田县", "", "Hotan, a county in Hotan City", "", "", "")
        fp = fingerprint(*old)
        row = dict(id="cc:1", fingerprint=fp, zh="", en="", ja="ホータン県", method="expression")
        note = dict(id=row["id"], fingerprint=fp, field="en", before=old[3],
                    after="Hotan, a county in Hotan Prefecture", reason="核对区划",
                    references="https://en.wikipedia.org/wiki/Hotan_County")
        self.assertEqual(core.check_correction(row, old, note), ("en", note["after"]))
        for text in ("Hotan County", "Hotan County / " + note["after"]):
            with self.assertRaisesRegex(ValueError, "lookup keys"):
                core.check_correction(row, old, dict(note, after=text))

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

    def test_complete_card_does_not_imply_target_sense_visible(self):
        targets = {("ja", "引けを取る"): {"wjj:1", "wjj:2"}}
        other = dict(set="ja", query="引けを取る", ids="jm:1", complete="true")
        result = core.search_hits(targets, [other])
        self.assertEqual((1, 0), (result["complete"], result["target_queries"]))
        result = core.search_hits(targets, [dict(other, ids="wjj:2,jm:1")])
        self.assertEqual((1, 1, 2), (result["target_queries"], result["target_senses"], result["senses"]))
        for report in ([], [other, other]):
            with self.assertRaises(ValueError):
                core.search_hits(targets, report)

    def test_batch_queries_use_one_wordnet_lemma_and_exclude_old_ids(self):
        self.db.execute("INSERT INTO senses VALUES(2,'wn:1-n','','','','new, fresh','','','')")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "heads.tsv"
            prev = Path(folder) / "previous.tsv"
            prev.write_text("id\tfingerprint\tzh\ten\tja\tmethod\nwjj:1\tabc\t旧\told\t\texpression\n",
                            encoding="utf-8")
            with patch.object(core, "completions", return_value=[self.row, {"id": "wn:1-n"}]):
                self.assertEqual(1, core.export_queries(self.db, path, prev))
            self.assertEqual(path.read_text(encoding="utf-8"), "en\tnew\n")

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

    def test_bird_requires_taxon_and_corroborating_name(self):
        words = ("北方鸵鸟", "(bird species of China) common ostrich (Struthio camelus)", "")
        row = dict(id="cc:123", ja="ダチョウ")
        hit = [2, "Struthio camelus", "Common Ostrich", "非洲鸵鸟", "鴕鳥", "ダチョウ"]
        core.check_bird(row, words, hit)
        for column, value in ((1, "Struthio molybdophanes"), (2, "Somali Ostrich"), (5, "キウイ")):
            wrong = hit.copy()
            wrong[column] = value
            with self.assertRaises(ValueError):
                core.check_bird(row, words, wrong)

    def test_disputed_senses_stay_in_queue_until_resolved(self):
        note = dict(id="wjj:1", fingerprint=self.row["fingerprint"],
                    revisions="ja@11 zh@33", reason="原义不一致")
        self.assertEqual(1, core.verify_conflicts(self.db, [note]))
        for invalid in (dict(note, revisions=""), dict(note, fingerprint="stale"), dict(note, reason=" ")):
            with self.assertRaises(ValueError):
                core.verify_conflicts(self.db, [invalid])
        self.fill(self.row)
        with self.assertRaises(ValueError):
            core.verify_conflicts(self.db, [note])

    def test_context_page_cannot_replace_sense_evidence(self):
        context = ["ja@100", "引けを取る", "ja", "a" * 64]
        proof = self.proof[self.row["id"]]
        proof["context"] = context
        invalid = [dict(self.row, method="parallel"), dict(self.row, method="idiom")]
        for row in invalid:
            with self.assertRaises(ValueError):
                self.fill(row)
        context[1] = "取り引き"
        with self.assertRaises(ValueError):
            self.fill(self.row)
        context[1] = "引けを取る"
        self.assertEqual(self.fill(self.row)["added"], 1)

    def test_figurative_and_spoken_senses_use_the_original_definition(self):
        expected = {
            "wzz:1032124:1": ("find joy in everything", "どんなことにも楽しみがある"),
            "wzz:985420:1": ("no way (emphatic rejection)", "何がそうだ、まさか（強い否定）"),
            "wzz:412927:1": ("no, thank you", "いいえ、結構です"),
        }
        found = {r["id"]: (r["en"], r["ja"]) for r in core.completions() if r["id"] in expected}
        self.assertEqual(expected, found)

    def test_priority_groups_ignore_new_names(self):
        self.db.execute("INSERT INTO senses VALUES(?, 'wd:Q1',?,?,?,?,?,?,?)",
                        (core.SIZE + 1, *self.original))
        self.assertEqual({"0": 0, "1": 1, "2": 0, "3": 0}, core.by_priority(self.db))
        self.fill(self.row)
        self.assertEqual(0, sum(core.by_priority(self.db).values()))

    def test_original_coverage_cannot_be_replaced_with_names(self):
        whole = dict(original=dict(records=core.SIZE, complete=core.BEFORE - 1),
                     names=dict(added=core.EXISTING_NAMES), expressions=core.EXISTING_EXPRESSIONS,
                     added=1, fields={"ja": 1}, methods={"triangle": 1})
        fixed = dict(records=core.SIZE, complete=core.BEFORE + 1, before=core.BEFORE,
                     ids=core.IDS, added=1, fields={"zh": 1, "en": 1}, methods={"expression": 1},
                     by_priority={"0": 0, "1": 0, "2": 0, "3": core.SIZE - core.BEFORE - 1},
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

    def test_corrections_only_change_source_gloss_after_full_validation(self):
        note = dict(id="wjj:1", fingerprint=self.row["fingerprint"], field="kana",
                    before=self.original[-1], after="人より劣ること。",
                    references="https://ja.wiktionary.org/w/index.php?oldid=123", reason="核对原释")
        for values in (dict(field="ja"), dict(field="id"), dict(before="stale"), dict(after=""),
                       dict(id="wjj:2"), dict(references=""), dict(reason=""), dict(fingerprint="bad")):
            with self.subTest(values=values), self.assertRaises(ValueError):
                core.fill(self.db, [self.row], self.proof, str, [dict(note, **values)])
        with self.assertRaises(ValueError):
            core.fill(self.db, [self.row], self.proof, str, [note, note])
        self.assertEqual(self.db.execute("SELECT zh,kana FROM senses").fetchone(), ("", self.original[-1]))
        with self.assertRaisesRegex(ValueError, "references"):
            core.fill(self.db, [self.row], self.proof, str, [note])
        self.proof[self.row["id"]]["references"] = [note["references"]]
        stats = core.fill(self.db, [self.row], self.proof, str, [note])
        self.assertEqual((stats["added"], stats["corrected"]), (1, 1))
        self.assertEqual(self.db.execute("SELECT ja,kana FROM senses").fetchone(), ("引けを取る", note["after"]))
        self.assertEqual(self.db.execute("SELECT * FROM lookup").fetchall(), [("引けを取る", 1)])

    def test_reviewed_reversals_are_fixed_once(self):
        changes = {row["id"]: row for row in core.completions()}
        notes = {row["id"]: row for row in core.records(core.CORRECTIONS, core.CORRECTION_HEADER)}
        for wid, corrected, target, text in [
                ("wze:2157925:1", "依靠", "ja", "頼る"), ("wze:2156945:2", "顺风", "ja", "追い風"),
                ("wje:675140:3", "開く", "zh", "开大"), ("wjj:642848:1", "身を引く", "zh", "退隐")]:
            self.assertIn(corrected, notes[wid]["after"])
            self.assertIn(text, changes[wid][target])
            self.assertEqual(changes[wid]["fingerprint"], notes[wid]["fingerprint"])
