import sqlite3
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from build_dictionary import create_tables, normalize
from expressions_v1 import add_variants, apply, audit, cards, mixed_forms, TABLE


class ExpressionTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        create_tables(self.db)

    def put(self, code, ja, tags="idiomatic expression", zh="察言观色", en="read the room"):
        return self.db.execute("""INSERT INTO senses(id,label,zh,pinyin,en,ipa,ja,kana)
            VALUES(?,?,?,'',?,'',?,'')""", (code, "JMdict · " + tags, zh, en, ja)).lastrowid

    def index(self, n, *keys):
        self.db.executemany("INSERT INTO lookup VALUES(?,?)", [(normalize(k), n) for k in keys])

    def hits(self, key):
        return list(self.db.execute("""SELECT zh,ja FROM lookup
            JOIN senses ON ordinal=sense WHERE term=? ORDER BY ordinal""", (normalize(key),)))

    def test_usage_cards_and_reverse_search(self):
        self.put("expr:193", "猫をかぶる", zh="装乖", en="pretend to be meek")
        stats = apply(self.db)
        self.assertEqual(300, stats["added"])
        self.assertEqual(14, len(stats["by_kind"]))
        for query, target in (("お互い様", "彼此彼此"), ("キドクスルー", "已读不回"),
                              ("read the room", "察言观色"), ("put on an innocent act", "装乖"),
                              ("外甥打灯笼", "外甥打灯笼，照旧"), ("you're on mute", "您开了静音")):
            self.assertEqual(target, self.hits(query)[0][0])
        self.assertEqual({"提起话题", "抚养长大"}, {z for z, _ in self.hits("bring up")})
        for (_, _, zh, _, en, _, ja, kana), keys in cards():
            for term in (*keys, zh, en, ja, kana):
                self.assertIn((zh, ja), self.hits(term))

    def test_invalid_or_duplicated_card_stops_import(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "data.tsv"
            header, row = TABLE.read_text(encoding="utf-8").splitlines()[:2]
            for bad in (row.replace("おたがいさま", "おたがうさま"), row + "\n" + row,
                        row.replace("日常口语", "人名"), row.replace("v1001", "v1")):
                path.write_text(header + "\n" + bad + "\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    list(cards(path))

    def test_unique_mixed_kana_only(self):
        self.assertEqual(["あたまを下げる", "頭をさげる"], list(mixed_forms("頭を下げる", "あたまをさげる")))
        self.assertEqual(["おとなの意見", "大人のいけん"], list(mixed_forms("大人の意見", "おとなのいけん")))
        # Two potential locations of の in the reading are an ambiguity.
        for spelling, kana in [("山の上", "やまののうえ"), ("駅前", "えきまえ"),
                               ("目に見える", "めがみえる"), ("音楽", "おんがく")]:
            self.assertEqual([], list(mixed_forms(spelling, kana)))

    def test_collision_and_same_entry(self):
        x = self.put("jm:1:1", "頭を下げる【あたまをさげる】", zh="低头", en="bow")
        self.put("jm:1:2", "頭を下げる【あたまをさげる】", zh="道歉", en="apologize")
        self.index(x, "あたまを下げる")
        self.put("jm:2:1", "声を上げる【こえをあげる】")
        self.put("jm:3:1", "声を挙げる【こえをあげる】")
        self.assertEqual(3, add_variants(self.db))
        self.assertEqual(1, len(self.hits("あたまを下げる")))
        self.assertEqual(2, len(self.hits("頭をさげる")))
        self.assertFalse(self.hits("声をあげる"))
        self.assertEqual(0, add_variants(self.db))

    def test_audit_requires_exact_routes_to_same_sense(self):
        one = self.put("jm:1:1", "空気を読む【くうきをよむ】")
        two = self.put("jm:1:2", "空気を読む、空気をよむ【くうきをよむ】")
        self.index(one, "察言观色", "空気を読む", "くうきをよむ")
        self.index(two, "read the room", "空気を読む", "空気をよむ", "くうきをよむ")
        self.assertEqual(0, audit(self.db)["groups"])
        self.index(one, "read the room")
        self.index(two, "察言观色")
        for i, tag in enumerate(("archaic · proverb", "noun (common) (futsuumeishi)")):
            n = self.put(f"jm:2:{i}", "周囲を窺う【しゅういをうかがう】", tags=tag)
            self.index(n, "察言观色", "周囲を窺う", "しゅういをうかがう", "read the room")
        result = audit(self.db)
        self.assertEqual(2, result["verified_records"])
        self.assertEqual(1, result["groups"])
