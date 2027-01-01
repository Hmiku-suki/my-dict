import csv
import io
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from audit_coverage import audit
from fill_gaps import apply, writer
from build_dictionary import create_tables, ROOT
from direct_phrases import append_phrases, check_pairs, phrases
from sense_review import choose, export, ratings, score, key, read_index
from supplement import fingerprint, supplement
from contrast import inspect


class LexiconTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_locked_supplement(self):
        wid = "jm:1:2"
        self.db.execute("INSERT INTO senses VALUES(1,?,'名','','','bank','','岸','')", (wid,))
        file = self.folder / "test.tsv"
        header = "id\tfingerprint\tzh\tmethod\tevidence\n"
        row = f"{wid}\t{fingerprint('名','岸','bank')}\t河岸\tgloss\t{wid}\n"
        file.write_text(header + row)
        self.assertEqual("河岸", supplement(self.db, {wid}, file)[wid][1])
        for bad in ["", row*2, row.replace("河岸", "待核"), row.replace("gloss", "zh_title")]:
            file.write_text(header + bad)
            with self.assertRaises(ValueError):
                supplement(self.db, {wid}, file)
        file.write_text(header + row)
        self.db.execute("UPDATE senses SET label='动'")
        with self.assertRaises(ValueError):
            supplement(self.db, {wid}, file)

    def test_specialist_senses_do_not_drift_to_common_english_meanings(self):
        # Known errors caught by checking the domain as well as the English gloss.
        with (ROOT / "data/jm-zh-v09.tsv").open(encoding="utf-8") as f:
            zh = {r["id"]: r["zh"] for r in csv.DictReader(f, delimiter="\t")}
        cases = [
            ("jm:1290350:2", "词语", "污染"),      # linguistics: contamination
            ("jm:1458630:1", "内接", "铭文"),      # geometry: inscription
            ("jm:1592320:2", "印版", "形式"),      # printing: form
            ("jm:1854530:3", "食物", "釉料"),      # food: glaze
            ("jm:2184380:1", "施事", "代理人"),    # grammar: agent
            ("jm:2466340:1", "簇射", "淋浴"),      # physics: cascade shower
            ("jm:2796530:1", "部分成交", "按批次"),  # finance: lot distribution
            ("jm:2853566:1", "元音", "空隙"),      # linguistics: hiatus
            ("jm:2853905:1", "袖带", "袖口"),      # medicine: cuff
            ("jm:2857628:1", "安打", "失误"),      # baseball: blooper
            ("jm:2862751:2", "拼版", "家具"),      # printing: furniture
            ("jm:2873049:1", "级数", "连载"),      # maths: series
        ]
        for wid, expected, incorrect in cases:
            with self.subTest(wid=wid):
                self.assertIn(expected, zh[wid])
                self.assertNotIn(incorrect, zh[wid])

    def test_direct_provenance_and_two_meanings(self):
        self.assertEqual({"ja": 99, "zh": 14, "project": 47}, append_phrases(self.db))
        meanings = self.db.execute("""SELECT zh FROM senses JOIN lookup ON ordinal=sense
                                      WHERE term='国士無双'""")
        self.assertEqual({"国士无双", "十三幺"}, {z for z, in meanings})
        item = dict(word="鼎の軽重を問う", lang_code="ja", translations=[dict(word="問鼎", lang_code="zh")])
        with patch("direct_phrases.phrases", return_value=[next(phrases())]):
            self.assertEqual([(30, item)], list(check_pairs("ja", [(30, item)])))
            for rows in [[], [(30, {**item, "word": "別義"})], [(30, {**item, "translations": []})]]:
                with self.assertRaises(ValueError):
                    list(check_pairs("ja", rows))

    def test_new_reverse_posting_preserves_existing_entries(self):
        rows = [(1, "jm:1"), (2, "jm:2"), (3, "jm:3")]
        self.db.executemany("INSERT INTO senses VALUES(?,?,'名','','','bank','','岸','')", rows)
        changes = {wid: ("zh", "河岸", "gloss", wid) for _, wid in rows}
        changes["jm:3"] = ("zh", "岸边（暂译）", "tentative", "jm:3")
        apply(self.db, changes, writer(io.StringIO()), {"jm:2", "jm:3"})
        self.assertEqual([("河岸", 1)], list(self.db.execute("SELECT * FROM lookup")))

    def test_audit_rejects_extra_aliases(self):
        self.db.execute("ATTACH ':memory:' AS old")
        self.db.execute("INSERT INTO senses VALUES(1,'jm:1','名','','','bank','','岸','')")
        self.db.execute("INSERT INTO lookup VALUES('岸',1)")
        for table in ("senses", "lookup"):
            self.db.execute(f"CREATE TABLE old.{table} AS SELECT * FROM main.{table}")
        self.db.execute("UPDATE main.senses SET zh='河岸'")
        direct = append_phrases(self.db)
        self.db.execute("INSERT INTO main.lookup VALUES('岸',2)")
        stats = dict(complete=161, coverage=dict(jm_supplement=1), direct=direct)
        with self.assertRaisesRegex(ValueError, "expression posting"):
            audit(self.db, [("jm:1", "zh", "河岸")], stats, True)

    def test_contrasts_are_matched_pairs(self):
        with (ROOT / "data/eval/contrast-v09.tsv").open(encoding="utf-8") as f:
            rows = list(csv.reader(f, delimiter="\t"))[1:]
        self.assertEqual(100, len({r[0] for r in rows}))
        self.assertEqual(50, len({r[1] for r in rows}))
        for a, b in zip(rows[::2], rows[1::2]):
            self.assertEqual(a[1], b[1])
            self.assertNotEqual(a[2], b[2])
            self.assertEqual(a[-2:], b[-2:][::-1])
        self.db.execute("INSERT INTO senses VALUES(1,'jm:1','','银行','','bank','','岸','')")
        self.assertEqual((False, True), next(inspect(self.db, [("jm:1", "岸", "bank", "河岸", "银行")]))[-2:])

    def test_sampling_scoring_and_adjudication(self):
        rows = [("big", str(i)) for i in range(9)] + [("small", "s")]
        pop, sample = choose(rows, 2)
        self.assertEqual((pop, sample), choose(reversed(rows), 2))
        cards = {code: (code, "岸", "", "bank", "河岸", "") for code in sample}
        export(self.folder, pop, sample, cards)
        loaded_pop, loaded_sample, loaded_cards = read_index(self.folder / "index.json")
        self.assertEqual(pop, loaded_pop)
        self.assertEqual(sample.keys(), loaded_sample.keys())
        self.assertEqual(cards, loaded_cards)
        path = self.folder / "A.tsv"
        pending = ratings(path, cards)
        a = dict.fromkeys(cards, "正确")
        a[key("s")] = "错义"
        self.assertNotIn("weighted_accuracy", score(pop, sample, a, pending))
        b = dict.fromkeys(cards, "正确")
        conflict = score(pop, sample, a, b)
        self.assertEqual([key("s")], conflict["adjudicate"])
        self.assertNotIn("weighted_accuracy", conflict)
        verdict = {**pending, key("s"): "不完整"}
        self.assertAlmostEqual(.9, score(pop, sample, a, b, verdict)["weighted_accuracy"])
        with self.assertRaises(ValueError):
            score(pop, sample, a, a, verdict)
        original = path.read_text()
        for stale in [original.replace("河岸", "银行"), original + original.splitlines()[1],
                      "\n".join(original.splitlines()[:-1])]:
            path.write_text(stale)
            with self.assertRaises(ValueError):
                ratings(path, cards)
