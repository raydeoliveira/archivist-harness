"""Tests for the comparison of a public copy with its private tree. All families are invented."""
from datetime import date
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import gedcom_model as gm  # noqa: E402
import public_copy as pc  # noqa: E402
import tree_rules as tr  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402

TODAY = gm.day_of(date(2026, 1, 1))
NOTHING = {"parents": {}, "partners": {}}


def facts_of(*records: str) -> tr.Facts:
    return tr.Facts(gm.parse_tree(gedcom(*records)), TODAY)


class PublicCopyTests(unittest.TestCase):
    def test_people_are_matched_by_name_and_the_most_dates(self) -> None:
        private = facts_of(person("I1", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700", "DEAT 1760"), person("I2", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700"), person("I3", "Rosa /Melro/", "F"))
        copy = facts_of(person("P7", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700"), person("P8", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700", "DEAT 1760"), person("I3", "Tecla /Melro/", "F"))
        self.assertEqual(pc.same_people(private.tree, copy.tree), {"@I1@": ["@P8@"], "@I2@": ["@P7@", "@P8@"]})

    def test_relatives_who_may_be_living_are_not_missed(self) -> None:
        child = person("C", "Rosa /Papoila/", "F", "BIRT 1921", "DEAT 1980")
        private = facts_of(child, person("T", "Hélder /Papoila/", "M", "BIRT 1935"), family("F", "T", "C"))
        self.assertEqual(pc.relatives_left_out(private, facts_of(child)), NOTHING)

    def test_parents_without_a_name_are_not_missed(self) -> None:
        child = person("C", "Rosa /Papoila/", "F", "BIRT 1701")
        private = facts_of(child, person("T", "//", "M", "BIRT 1670"), family("F", "T", "", "C"))
        self.assertEqual(pc.relatives_left_out(private, facts_of(child)), NOTHING)

    def test_one_parent_in_the_copy_is_enough(self) -> None:
        people = person("C", "Rosa /Papoila/", "F", "BIRT 1701"), person("T", "Tomé /Papoila/", "M", "BIRT 1670")
        private = facts_of(*people, person("Z", "Zita /Melro/", "F"), family("F", "T", "Z", "C"))
        self.assertEqual(pc.relatives_left_out(private, facts_of(*people, family("F", "T", "", "C"))), {"parents": {}, "partners": {"@T@": ["Zita Melro"]}})

    def test_a_second_card_with_the_parents_is_enough(self) -> None:
        one, two = person("I1", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700"), person("I2", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700")
        father = person("T", "Tomé /Papoila/", "M", "BIRT 1670")
        private = facts_of(one, two, father, family("F", "T", "", "I1"))
        copy = facts_of(one.replace("I1", "P1"), two.replace("I2", "P2"), father, family("F", "T", "", "P2"))
        self.assertEqual(pc.relatives_left_out(private, copy), NOTHING)


if __name__ == "__main__":
    unittest.main()
