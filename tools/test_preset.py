from contextlib import closing
from io import BytesIO
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

from build_dictionary import create_tables
from lexicon_delta import make_patch
from pack import HEADER, MAX_PRESET, U32, pack, read_layout
from verify_pack import verify


class PresetTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db, self.base, self.new = (Path(folder.name) / name for name in
                                        ("stage.db", "base.syd", "new.syd"))
        with closing(sqlite3.connect(self.db)) as db, db:
            create_tables(db)
            db.executemany("INSERT INTO senses VALUES(?,?,?,?,?,?,?,?,?)", (
                (i, f"id:{i}", "名词", f"中文{i}", "", f"common word {i}", "", "日本語", "")
                for i in range(1, 4097)))
            db.executemany("INSERT INTO lookup VALUES(?,?)", (
                (f"word{i:04}", i) for i in range(1, 4097)))

    def test_deterministic_training_and_round_trip(self):
        pack(self.db, self.base)
        pack(self.db, self.new)
        self.assertEqual(self.base.read_bytes(), self.new.read_bytes())
        with self.base.open("rb") as source:
            _, seed = read_layout(source)
        self.assertLessEqual(len(seed), MAX_PRESET)
        for text in ("\0名词\0", "common ", "中文", "日本"):
            self.assertIn(text.encode(), seed)
        verify(self.db, self.new)

    def test_append_preserves_all_existing_blocks(self):
        pack(self.db, self.base)
        before = self.base.read_bytes()
        old_offsets, seed = read_layout(BytesIO(before))
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT INTO senses VALUES(4097,'new','词组','新闻','','news news','','新聞','')")
            db.execute("INSERT INTO lookup VALUES('zzz',4097)")
        pack(self.db, self.new)
        self.assertNotEqual(seed, read_layout(BytesIO(self.new.read_bytes()))[1])
        subprocess.run([sys.executable, str(Path(__file__).with_name("pack.py")),
                        self.db, self.new, "--reuse-preset", self.base], check=True)
        after = self.new.read_bytes()
        new_offsets, new_seed = read_layout(BytesIO(after))
        self.assertEqual(seed, new_seed)
        spans = {after[i:j] for i, j in zip(new_offsets, new_offsets[1:])}
        for i, j in zip(old_offsets[1:-2], old_offsets[2:-1]):
            self.assertIn(before[i:j], spans)
        self.assertLess(len(make_patch(before, after)), len(after) // 10)
        verify(self.db, self.new)

    def test_legacy_index_without_seed(self):
        with patch("pack.compress_index", lambda data: zlib.compress(data, 9)):
            pack(self.db, self.base, use_preset=False)
        pack(self.db, self.new, reuse_preset=self.base)
        self.assertEqual(self.base.read_bytes(), self.new.read_bytes())
        with self.assertRaises(ValueError):
            pack(self.db, self.new, use_preset=False, reuse_preset=self.base)

    def test_bad_base_preserves_destination(self):
        pack(self.db, self.base)
        good = self.base.read_bytes()
        self.new.write_bytes(good)
        *fields, directory, length = HEADER.unpack_from(good)
        catalog = zlib.decompress(good[directory:])
        _, seed = read_layout(BytesIO(good))
        bad_length = catalog.replace(U32.pack(len(seed)) + seed, U32.pack(MAX_PRESET + 1) + seed)
        for damaged in (b"", good[:-1], good + b"extra",
                        HEADER.pack(*fields, directory, length - 1) + good[HEADER.size:],
                        good[:directory] + zlib.compress(bad_length)):
            self.base.write_bytes(damaged)
            with self.assertRaises(ValueError):
                pack(self.db, self.new, reuse_preset=self.base)
            self.assertEqual(self.new.read_bytes(), good)
            self.assertFalse(self.new.with_suffix(".syd.new").exists())


if __name__ == "__main__":
    unittest.main()
