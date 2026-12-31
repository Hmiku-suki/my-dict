from collections import defaultdict
import sqlite3
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from build_dictionary import PACK, ROOT, FIELDS, SOURCE, digest, entries, keys, normalize, stage
from pack import pack
from verify_pack import verify

REFERENCE = ROOT / "tools/reference"


class DictionaryTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name) / "stage.db"
        stage(self.source)
        self.db = sqlite3.connect(self.source)
        self.addCleanup(self.db.close)
        self.exact = (REFERENCE / "lookup.sql").read_text(encoding="utf-8")
        self.prefix = (REFERENCE / "prefix.sql").read_text(encoding="utf-8")

    def test_database_matches_source(self):
        self.assertEqual(self.db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])
        metadata = dict(self.db.execute("SELECT * FROM metadata"))
        self.assertEqual(metadata["tsv_sha256"], digest(SOURCE))
        verify(self.source, PACK)
        expected = {(key, row["id"]) for row in entries() for key in keys(row)}
        actual = set(self.db.execute("SELECT term, id FROM lookup JOIN senses ON sense=ordinal"))
        self.assertEqual(expected, actual)

    def test_round_trip_across_blocks(self):
        path = self.source.with_suffix(".syd")
        self.db.execute("INSERT INTO lookup VALUES('𠮷',1)")
        self.db.execute("INSERT INTO lookup SELECT '同形',ordinal FROM senses")
        self.db.commit()
        pack(self.source, path, index_rows=2, sense_rows=3)
        verify(self.source, path)
        # Missing end of the directory must be detected.
        import zlib
        path.write_bytes(path.read_bytes()[:-1])
        with self.assertRaises(zlib.error):
            verify(self.source, path)

    def test_all_exact_results_and_every_prefix(self):
        index = defaultdict(list)
        for row in entries():
            for key in keys(row):
                index[key].append(tuple(row[field] for field in FIELDS))
        for key, senses in index.items():
            self.assertEqual(self.db.execute(self.exact, [key]).fetchall(), senses, key)

        # Independent reference in source order. A sense may have many matching aliases.
        expected = defaultdict(list)
        for key in sorted(index):
            for end in range(1, len(key)):
                bucket = expected[key[:end]]
                for sense in index[key]:
                    if len(bucket) < 5 and sense not in bucket:
                        bucket.append(sense)
        for prefix, senses in expected.items():
            if prefix not in index:
                self.assertEqual(self.db.execute(self.exact, [prefix]).fetchall(), [])
                self.assertEqual(self.db.execute(self.prefix, [prefix]).fetchall(), senses, prefix)

    def test_index_scan(self):
        for sql in (self.exact, self.prefix):
            plan = self.db.execute("EXPLAIN QUERY PLAN " + sql, ("b",)).fetchall()
            self.assertTrue(any("SEARCH k USING PRIMARY KEY" in r[-1] for r in plan), plan)
            self.assertFalse(any("SCAN " in r[-1] or "FOR ORDER BY" in r[-1] for r in plan), plan)

    def test_no_artificial_limit_on_meanings_or_aliases(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.db.backup(db)
        last = db.execute("SELECT max(ordinal) FROM senses").fetchone()[0]
        for i in range(1, 121):
            db.execute("INSERT INTO senses VALUES (?,?,?,?,?,?,?,?,?)",
                       (last + i, f"test-{i}", "label", "词", "cí", "word", "", "言葉", "ことば"))
            db.execute("INSERT INTO lookup VALUES (?,?)", ("many", last + i))
            db.execute("INSERT INTO lookup VALUES (?,?)", (f"same{i:03d}", last + 1))
        for i in range(2, 6):
            db.execute("INSERT INTO lookup VALUES (?,?)", (f"samez{i}", last + i))
        self.assertEqual(len(db.execute(self.exact, ["many"]).fetchall()), 120)
        self.assertEqual([r[0] for r in db.execute(self.prefix, ["same"])],
                         [f"test-{i}" for i in range(1, 6)])

    def test_literal_prefix(self):
        for q in ["%", "_", "b%", "𠮷", "' OR 1=1"]:
            for sql in (self.exact, self.prefix):
                self.assertEqual(self.db.execute(sql, [q]).fetchall(), [])
        self.assertEqual(normalize(" ﾘﾝｺﾞ "), "りんご")


if __name__ == "__main__":
    unittest.main()
