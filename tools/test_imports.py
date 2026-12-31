"""Small synthetic cases for the dictionary import rules. No network or licensed files needed."""
from collections import Counter, defaultdict
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import fromstring

from build_lexicons import build
from import_lexicons import can_join, english_keys, indexed, jm_senses, pinyin_keys


class ImportTest(unittest.TestCase):
    def test_unreviewed_input_fails_before_any_import(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "cedict.gz").write_bytes(b"changed upstream release")
            with self.assertRaisesRegex(ValueError, "Unreviewed source"):
                build(path, {"cedict.gz": {"sha256": "0" * 64}})

    def test_phrases_and_pinyin(self):
        self.assertEqual(list(english_keys(["to march", "bank (of a river)", "sea lion"])),
                         ["to march", "march", "sea lion"])
        self.assertTrue({"lü4", "lv", "lü", "lu:4"}.issubset(indexed(pinyin_keys("lu:4"))))

    def test_concepts_need_confirmed_ids(self):
        self.assertTrue(can_join(("i123",), ("i123",)))
        self.assertTrue(can_join(("i123",), None))
        self.assertFalse(can_join(("",), ("",)))
        self.assertFalse(can_join(("i123",), ("i124",)))
        self.assertFalse(can_join(None, ("",)))

    def test_readings_and_writings_only_with_permitted_meanings(self):
        entry = fromstring("""<entry><ent_seq>1234</ent_seq>
            <k_ele><keb>甲</keb></k_ele><k_ele><keb>乙</keb></k_ele>
            <r_ele><reb>あ</reb><re_restr>甲</re_restr></r_ele>
            <r_ele><reb>い</reb><re_restr>乙</re_restr></r_ele>
            <r_ele><reb>ウ</reb><re_nokanji/></r_ele>
            <sense><stagk>甲</stagk><pos>noun</pos><gloss>first</gloss></sense>
            <sense><stagr>い</stagr><gloss>second</gloss><gloss xml:lang="ger">zwei</gloss></sense>
            <sense><stagr>ウ</stagr><gloss>third</gloss></sense>
            <sense><stagk>甲</stagk><stagr>ウ</stagr><gloss>conflict</gloss></sense>
            </entry>""")
        stats = Counter()
        rows = list(jm_senses(entry, stats, defaultdict(set)))
        self.assertEqual([set(terms) for _, terms in rows],
                         [{"甲", "あ", "first"}, {"乙", "い", "second"}, {"ウ", "third"}])
        self.assertEqual(stats["no_displayable_pair"], 1)
        self.assertEqual(rows[1][0][4], "second")
        self.assertIn("noun", rows[1][0][1])

    def test_search_only_alias_cannot_be_displayed(self):
        entry = fromstring("""<entry><ent_seq>15</ent_seq>
            <k_ele><keb>甲</keb></k_ele>
            <k_ele><keb>乙</keb><ke_inf>search-only kanji form</ke_inf></k_ele>
            <r_ele><reb>あ</reb></r_ele>
            <sense><gloss>entry</gloss></sense></entry>""")
        [(row, terms)] = jm_senses(entry, Counter(), defaultdict(set))
        self.assertIn("乙", terms)
        self.assertNotIn("乙", row[6])


if __name__ == "__main__":
    unittest.main()
