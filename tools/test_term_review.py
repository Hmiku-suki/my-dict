import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fixed_core
import term_review as terms


class TermReviewTest(unittest.TestCase):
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
