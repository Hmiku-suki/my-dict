import hashlib
import sqlite3
import unittest
from build_dictionary import ASSETS, DB, SOURCE, entries, keys, normalize


class DictionaryTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        self.addCleanup(self.db.close)
        self.sql = (ASSETS / "lookup.sql").read_text(encoding="utf-8")

    def test_database_matches_source(self):
        self.assertEqual(self.db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])
        metadata = dict(self.db.execute("SELECT * FROM metadata"))
        self.assertEqual(metadata["tsv_sha256"], hashlib.sha256(SOURCE.read_bytes()).hexdigest())
        expected = {(key, row["id"]) for row in entries() for key in keys(row)}
        actual = set(self.db.execute("SELECT term, id FROM lookup JOIN senses ON sense=ordinal"))
        self.assertEqual(expected, actual)
        for key, sense in expected:
            hits = self.db.execute(self.sql, [key, key]).fetchall()
            self.assertEqual(hits[0][0], key)
            self.assertIn(sense, [row[1] for row in hits if row[0] == key])

    def test_index_scan(self):
        plan = self.db.execute("EXPLAIN QUERY PLAN " + self.sql, ("b", "b")).fetchall()
        self.assertTrue(any("SEARCH k USING PRIMARY KEY" in r[-1] for r in plan), plan)

    def test_literal_prefix(self):
        for q in ["%", "_", "b%", "𠮷"]:
            self.assertEqual(self.db.execute(self.sql, [q, q]).fetchall(), [])
        self.assertEqual(normalize(" ﾘﾝｺﾞ "), "りんご")


if __name__ == "__main__":
    unittest.main()
