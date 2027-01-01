import sqlite3
import unittest

from build_dictionary import create_tables, normalize
from terms_v1 import apply


MATH = ("Q848375", "隐函数定理", "Implicit function theorem", "陰函数定理", ["別名"])
AIRPORT = ("Q17704", "香港国际机场", "Hong Kong International Airport", "香港国際空港", [])
SOCIAL = ("Q662175", "语言改革", "Language reform", "言語改革", [])
MEDICAL = ("Q1327700", "反应性关节炎", "Reactive arthritis", "反応性関節炎", [])


class TermTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)

    def hits(self, value):
        return list(self.db.execute("""SELECT id FROM senses JOIN lookup ON ordinal=sense
                                       WHERE term=? ORDER BY ordinal""", (normalize(value),)))

    def test_three_routes_one_entity_and_fixed_order(self):
        rows = [MATH, MEDICAL, AIRPORT, SOCIAL]
        stats = apply(self.db, iter(rows))
        self.assertEqual(4, stats["added"])
        self.assertEqual({"术语对照": 3, "地名对照": 1}, stats["by_kind"])
        self.assertEqual(12, stats["keys"])
        for qid, zh, en, ja, _ in rows:
            for term in (zh, en.lower(), ja):
                self.assertEqual([("term:" + qid,)], self.hits(term))
        self.assertFalse(self.hits("別名"))
        ids = list(self.db.execute("SELECT id FROM senses ORDER BY ordinal"))
        self.assertEqual([("term:Q17704",), ("term:Q662175",), ("term:Q848375",), ("term:Q1327700",)], ids)
        self.assertEqual(0, apply(self.db, reversed(rows))["added"])

    def test_shared_cjk_key_and_traditional_spelling(self):
        self.db.execute("INSERT INTO senses VALUES(1,'cc:1','','数／數','','','','','')")
        self.db.execute("INSERT INTO senses VALUES(2,'cc:2','','对／對','','','','','')")
        row = ("Q9", "自然對數", "Natural logarithm", "自然対数", [])
        shared = ("Q10", "物理教育", "Physics education", "物理教育", [])
        stats = apply(self.db, [row, shared])
        self.assertEqual(6, stats["postings"])
        for key in ("自然對數", "自然对数"):
            self.assertEqual([("term:Q9",)], self.hits(key))
        self.assertEqual([("term:Q10",)], self.hits("物理教育"))

    def test_whole_entity_rejected_for_any_collision(self):
        self.db.execute("INSERT INTO senses VALUES(1,'old','','语言改革','','','','','')")
        self.db.execute("INSERT INTO lookup VALUES(?,1)", (normalize(MATH[2]),))
        reserve = ("Q1", AIRPORT[1], "Other", "その他", [])
        rows = [MATH, SOCIAL, reserve, AIRPORT, MEDICAL, MEDICAL]
        self.assertEqual(0, apply(self.db, iter(rows))["added"])
        self.assertEqual([("old",)], self.hits(MATH[2]))
        self.assertFalse(self.hits(MATH[1]))
        self.assertEqual(1, self.db.execute("SELECT count(*) FROM senses").fetchone()[0])

    def test_normalized_collision_across_entities(self):
        # Spaces and apostrophes are removed by the app's key normalizer.
        alternative = ("Q11", "其他名词", "Language re'form", "その他", [])
        self.assertEqual(0, apply(self.db, [alternative, SOCIAL])["added"])
        self.assertFalse(self.hits(SOCIAL[3]))

    def test_caller_can_roll_back(self):
        self.assertEqual(1, apply(self.db, [SOCIAL])["added"])
        self.db.rollback()
        self.assertFalse(self.hits(SOCIAL[1]))
        self.assertEqual(0, self.db.execute("SELECT count(*) FROM senses").fetchone()[0])

    def test_not_an_encyclopedia_index(self):
        rows = [
            ("Q1", "山田花子", "Hanako Yamada", "山田花子", []),
            ("Q2", "魔山", "The Magic Mountain", "魔の山", []),
            ("Q3", "地理学列表", "List of geography", "地理学一覧", []),
            ("Q4", "配位数", "Coordination number (chemistry)", "配位数", []),
            ("Q5", "伦敦", "London", "ロンドン", []),
            ("Q6", "火星年", "2025", "火星年", []),
            ("Q7", "交响曲", "Symphony", "交響曲", []),
            ("Q8", "三角函数", "123", "三角関数", []),
            ("Q9", "程序设计", "Program design", "プログラミング", []),
            ("Q0", *MATH[1:]),
        ]
        self.assertEqual(0, apply(self.db, rows)["added"])


if __name__ == "__main__":
    unittest.main()
