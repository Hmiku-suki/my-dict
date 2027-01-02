import unittest

from check_taxonomy import verify


class TaxonomyTest(unittest.TestCase):
    def verify(self, name="Panthera", rank="genus", group="Mammalia", number=2):
        return verify({"wn:1": [name, rank, group, number]}, [
            ("nodes.dmp", [b"1\t|\t1\t|\tno rank\t|\t\n", b"2\t|\t3\t|\tgenus\t|\t\n",
                           b"3\t|\t1\t|\tclass\t|\t\n", b"4\t|\t4\t|\tgenus\t|\t\n"]),
            ("names.dmp", [b"2\t|\tPanthera\t|\t\t|\tscientific name\t|\n",
                           b"2\t|\tbig cats\t|\t\t|\tcommon name\t|\n",
                           b"3\t|\tMammalia\t|\t\t|\tscientific name\t|\n",
                           b"4\t|\tPanthera\t|\t\t|\tscientific name\t|\n"]),
        ])

    def test_name_is_insufficient_without_rank_and_ancestry(self):
        self.assertEqual(self.verify(), {"genus": 1})
        for change in (dict(rank="family"), dict(name="big cats"), dict(group="Aves"), dict(number=4)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(**change)
