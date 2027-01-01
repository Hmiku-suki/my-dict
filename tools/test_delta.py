from pathlib import Path
from struct import Struct
import tempfile
import unittest
import sqlite3

import build_dictionary
from lexicon_delta import make_patch, SIGNED
from pack import pack, U32


class DeltaTest(unittest.TestCase):
    def test_delta_reuses_unchanged_blocks(self):
        with tempfile.TemporaryDirectory() as directory:
            db, old, new = (Path(directory) / n for n in ("test.db", "old.syd", "new.syd"))
            build_dictionary.stage(db)
            pack(db, old, index_rows=32, sense_rows=4)
            conn = sqlite3.connect(db)
            with conn:
                conn.execute("UPDATE senses SET en='new wording' WHERE ordinal=20")
            conn.close()
            pack(db, new, index_rows=32, sense_rows=4)
            before, after = old.read_bytes(), new.read_bytes()
            patch = make_patch(before, after)
            self.assertLess(len(patch), len(after) // 2)
            i, actual = SIGNED.size, bytearray()
            while i < len(patch):
                n, = Struct(">i").unpack_from(patch, i)
                i += 4
                if n < 0:
                    position, = U32.unpack_from(patch, i)
                    actual.extend(before[position:position - n])
                    i += 4
                else:
                    actual.extend(patch[i:i + n])
                    i += n
            self.assertEqual(after, actual)
