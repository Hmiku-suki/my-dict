import csv
from collections import Counter
from unittest.mock import patch
import unittest
import sqlite3
from contextlib import closing

from build_dictionary import ROOT, normalize
from build_phrases import expressions
from import_lexicons import pinyin_keys, selections, selected_record
from wiki_lexicon import wiki_rows, wiktionary, reverse_key
from verify_concepts import evidence
from score_reviews import compare


class QualityTest(unittest.TestCase):
    def test_queries_are_unique_and_have_targets(self):
        for lang in ("en", "ja", "zh"):
            rows = (ROOT / f"data/eval/{lang}.tsv").read_text(encoding="utf-8").splitlines()
            self.assertEqual(1000, len(rows))
            self.assertEqual(1000, len({normalize(row.split("\t")[0]) for row in rows}))
            for row in rows:
                word, targets = row.split("\t")
                self.assertTrue(word and targets != "-" and all(targets.split("|")))

    def test_japanese_targets_are_a_fixed_sample(self):
        directory = ROOT / "data/eval"
        subset = (directory / "zh-ja.tsv").read_text(encoding="utf-8").splitlines()
        words = (directory / "zh.tsv").read_text(encoding="utf-8").splitlines()[4::10]
        self.assertEqual([q.split("\t")[0] for q in words], [q.split("\t")[0] for q in subset])
        self.assertTrue(all(all(q.split("\t")[1].split("|")) for q in subset))

    def test_review_counts_exclude_pending_and_require_matching_cards(self):
        card = {"第1条": "测试"}
        reference = {"测试": (card, ("", "", ""))}
        approved = {"测试": (card, ("1", "否", "是"))}
        self.assertEqual(1, compare(reference, approved, reference)["pending"])
        self.assertEqual(0, compare(reference, approved, reference)["top3"])
        counts = compare(reference, approved, approved)
        self.assertEqual((1, 0, 1), (counts["top3"], counts["error"], counts["trilingual"]))
        with self.assertRaises(ValueError):
            compare(reference, approved, {"测试": ({}, ("1", "否", "是"))})

    def test_tones_and_v(self):
        for raw, marked in [("zhong1 guo2", "zhōng guó"), ("lu:4 se4", "lǜ sè"),
                            ("xue2 xi2", "xué xí"), ("liu2", "liú"), ("gui3", "guǐ"),
                            ("mei2 you3", "méi yǒu"), ("ma5", "ma")]:
            self.assertIn(marked, set(pinyin_keys(raw)))

    def test_word_and_gloss_have_independent_languages(self):
        data = dict(word="雨の日", lang_code="ja", pos="noun",
                    forms=[dict(form="雨の日", tags=["canonical"], ruby=[["雨", "あめ"], ["日", "ひ"]])],
                    senses=[{"glosses": ["下雨的日子"]}, {"glosses": ["下雨的日子"]},
                            {"glosses": ["<span>噪声"]}, {"glosses": [":Template:可數 日期"]},
                            {"glosses": ["（以下詞條尚未創建：雨。）"]}, {"form_of": [{}], "glosses": ["错配"]}])
        [(row, terms)] = wiki_rows("zh", 5, data)
        self.assertEqual(row[0], "wzj:5:1")
        self.assertEqual(row[2:7], ("下雨的日子", "", "", "", "雨の日"))
        self.assertEqual(terms, ["雨の日", "あめのひ"])
        self.assertEqual([], list(wiki_rows("ja", 5, data)))

    def test_direct_evidence_is_a_whole_translation(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
            CREATE TABLE senses(ordinal, id, zh, ja);
            CREATE TABLE lookup(term,sense);
            INSERT INTO lookup VALUES ('仕事',1);
            INSERT INTO senses VALUES (1,'wzj:1:1','工作室','仕事');
            """)
            row = ("", "", "工作", "", "job", "", "仕事")
            self.assertFalse(evidence(db, row))
            db.execute("UPDATE senses SET zh='工作，职务'")
            self.assertEqual(evidence(db, row), {"ja-zh": "wzj:1:1"})

    def test_reverse_terms_belong_to_one_sense_only(self):
        article = dict(word="バー", pos="noun", lang_code="ja",
                       senses=[{"glosses": [g]} for g in ("酒吧", "横杆", "长条状物体", "木棒，铁棒")])
        heads = {"zh": {"酒吧", "横杆", "木棒"}, "ja": {"バー"}}
        with patch("wiki_lexicon.articles", side_effect=[[(10, article)], []]):
            stats = Counter()
            output = list(wiktionary(None, stats, heads))
        self.assertEqual([keys for _, keys in output],
                         [["バー", "酒吧"], ["バー", "横杆"], ["バー"], ["バー"]])
        self.assertEqual(stats["reverse_postings"], 2)
        # A later entry cannot legitimize its own gloss.
        self.assertIsNone(reverse_key(("wzj:1:1", "名 · 古", "木棒", "", "", "", "棒", ""),
                                      ["棒"], heads))

    def test_v05_regression_index(self):
        with (ROOT / "data/eval/regressions-v05.tsv").open(encoding="utf-8") as file:
            rows = list(csv.DictReader(file, delimiter="\t"))
        self.assertEqual(Counter(zh=20, en=52, ja=21), Counter(r["lang"] for r in rows))
        indexed = {s[0]: terms for s, terms in expressions()}
        for case in rows:
            for wid in case["expected"].split(","):
                self.assertIn(normalize(case["query"]), indexed[wid])

    def test_supplementary_queries_do_not_overlap(self):
        with (ROOT / "data/eval/extra-before-v06.tsv").open(encoding="utf-8") as file:
            baseline = list(csv.DictReader(file, delimiter="\t"))
        self.assertEqual(300, len(baseline))
        for lang in ("en", "ja", "zh"):
            def inputs(prefix):
                with (ROOT / f"data/eval/{prefix}{lang}.tsv").open(encoding="utf-8") as file:
                    result = set()
                    for word, hints in csv.reader(file, delimiter="\t"):
                        self.assertTrue(all(hints.split("|")))
                        result.add(normalize(word))
                    return result
            with (ROOT / f"data/eval/extra-{lang}.tsv").open(encoding="utf-8") as file:
                self.assertEqual(list(csv.reader(file, delimiter="\t")),
                                 [[r["query"], r["target"]] for r in baseline if r["lang"] == lang])
            extra = inputs("extra-")
            self.assertEqual(len(extra), 100)
            self.assertTrue(inputs("").isdisjoint(extra))

    def test_concepts_and_phrases(self):
        self.assertEqual(500, len(selections()))
        rows = list(expressions())
        self.assertEqual(1180, len({row[0] for row, terms in rows}))
        for row, terms in rows:
            self.assertTrue(all(normalize(row[i]) in terms for i in (2, 4, 6, 7)))
        with self.assertRaises(ValueError):
            selected_record(("wn:1", "title", "甲", "", "one", "", "乙", ""),
                            {"zh": "0", "ja": "0", "fingerprint": "wrong"})


if __name__ == "__main__":
    unittest.main()
