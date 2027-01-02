import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fixed_core
import term_review as terms


class TermReviewTest(unittest.TestCase):
    def test_p3_crosscheck_compares_specialists_and_loanwords_in_all_directions(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as directory:
            rows = [dict(id=f"wn:{n}", evidence=json.dumps(dict(subject=subject)))
                    for n, subject in enumerate(["med", "law", "sci", "loan", "local", "bio"])]
            path = Path(directory) / "report.tsv"
            db = sqlite3.connect(":memory:")
            self.addCleanup(db.close)
            db.execute("CREATE TABLE senses(id,ordinal,zh,en,ja)")
            db.executemany("INSERT INTO senses VALUES(?,1,'心脏','heart','心臓')", [(r["id"],) for r in rows])
            with patch.object(terms, "records", return_value=rows), patch.object(terms, "translate") as translate:
                translate.side_effect = lambda _, pair, texts: {t: "heart" for t in texts}
                self.assertEqual(terms.review(db, None, None, path, p3=True), {2: 4})
                self.assertEqual(translate.call_count, 4)
            with path.open(encoding="utf-8") as source:
                data = list(csv.DictReader(source, delimiter="\t"))
            self.assertEqual([r["subject"] for r in data], ["med", "law", "sci", "loan"])
            self.assertTrue(all(r["exact_directions"] == "zh_en ja_en" for r in data))

    def test_legal_terms_pin_version_and_preserve_scope_and_alternatives(self):
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "moj.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(terms.MOJ_HEADER)
                for n, en in enumerate(("opponent", "the other party/other parties"), 1):
                    writer.writerow(["相手方", "", str(n), en, "in a\ncontract", "", "", "", "", ""])
            with self.assertRaisesRegex(ValueError, "19.0"):
                list(terms.legal_terms(path))
            with patch.object(terms, "MOJ_19", sha256(path.read_bytes()).hexdigest()):
                self.assertEqual(list(terms.legal_terms(path)), [
                    ("moj:19:1", ("", "opponent", "相手方"), "1", "in a contract"),
                    ("moj:19:2", ("", "the other party/other parties", "相手方"), "2", "in a contract"),
                ])

    def test_same_spelling_gets_candidates_but_never_auto_fills(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "queue.tsv"
            out = file.with_suffix(".out")
            old = ("id\tfingerprint\tpriority\ten\n"
                   "wn:1\ta\t3\tshock\nwn:2\tb\t3\tshock\nwn:3\tc\t1\tshock\n")
            file.write_text(old, encoding="utf-8")
            catalog = [("HP:0031273", ("休克", "Shock", "ショック"))]
            with patch.object(terms, "catalogue", return_value=catalog):
                self.assertEqual({"HP": 2}, terms.candidates(None, file, out))
            self.assertEqual(old, file.read_text(encoding="utf-8"))
            self.assertEqual(out.read_text().splitlines()[1:], [
                "wn:1\ta\tHP:0031273", "wn:2\tb\tHP:0031273"])
            with patch.object(terms, "catalogue", return_value=catalog), self.assertRaises(FileExistsError):
                terms.candidates(Path(folder), file, file)

    def test_curated_negative_controls(self):
        changes = {row["id"]: row for row in fixed_core.completions()}
        self.assertEqual("眼振", changes["wn:00337605-n"]["ja"])
        # Waterfall, hair, astronomical coma, figurative contradiction, weight vs volume.
        excluded = {"wn:09237918-n": "HP:0000518", "wn:07962500-n": "HP:0031273",
                    "wje:11733:2": "HP:0001259", "wze:29347:2": "HP:0100753",
                    "wzj:572897:1": "unit:volume-dram"}
        for row in fixed_core.records(fixed_core.SOURCES, "id evidence"):
            if row["id"] in excluded:
                self.assertNotEqual(excluded[row["id"]], json.loads(row["evidence"]).get("term"))

    def test_agreement_is_directional_and_preserves_signs(self):
        words = dict(zh="低钾", en="low K+", ja="低カリウム")
        result = dict(en_zh="低钾。", zh_en="low K", en_ja="低カリウム性", ja_en="low K+")
        self.assertEqual(["en_zh", "ja_en"], terms.agreements(words, result))

    def test_official_hpo_labels_require_same_concept_and_english(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for lang in ("en", "zh", "ja"):
                (path / lang).write_text("<ldml/>")
            for lang, value in (("zh", "眼球震颤"), ("ja", "眼振")):
                page = ("translation_status\tpredicate_id\ttranslation_language\tsource_language\t"
                        "translation_value\tsubject_id\tsource_value\n")
                for key, label, status in [("1", "nystagmus", "OFFICIAL"),
                                           ("2", lang, "OFFICIAL"), ("3", "test", "NOT_TRANSLATED")]:
                    page += f"{status}\trdfs:label\t{lang}\ten\t{value}\tHP:{key}\t{label}\n"
                (path / ("hp-" + lang)).write_text(page, encoding="utf-8")
            self.assertEqual([("HP:1", ("眼球震颤", "nystagmus", "眼振"))], list(terms.catalogue(path)))

    def test_saved_checks_match_the_actual_accepted_terms(self):
        links = {}
        for row in fixed_core.records(fixed_core.SOURCES, "id evidence"):
            concept = json.loads(row["evidence"]).get("term")
            if concept:
                links[row["id"]] = concept
        docs = Path(__file__).resolve().parents[1] / "docs"
        with (docs / "term-check.tsv").open(encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                self.assertEqual(links.pop(row["id"]), row["concept"])
                self.assertLessEqual(set(row["exact_directions"].split()), set(terms.PAIRS) | {"-"})
                self.assertEqual(row["wiki_languages"] == "-", row["wiki_reference"] == "-")
        self.assertFalse(links)
        filled = {row["id"] for row in fixed_core.completions()}
        with (docs / "phrase-review.tsv").open(encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                self.assertNotIn(row["id"], filled)
                self.assertTrue(row["reason"].strip())
