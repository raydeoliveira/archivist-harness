"""Tests for what an old empty search proves. All families and shelf codes are invented."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import empty_searches as es  # noqa: E402
import gedcom_model as gm  # noqa: E402
from test_tree_check import gedcom, person  # noqa: E402


class EmptySearchTests(unittest.TestCase):
    def test_the_people_that_a_line_looked_for(self) -> None:
        for text, names in {
            "| CNT14/3/7 | 1695-1705 | full size | nobody, for Ivo Melro, Zita da Rosa and Tomé | - |": ["Ivo Melro", "Zita da Rosa", "Tomé"],
            "nobody called Papoila on images 1-60": ["Papoila"],
            '{"book": "CNT14/3/7", "target_ancestor": "@I12@ Joana Trigueira (@F3@) / C1", "years": "1700"}': ["Joana Trigueira"],
            "Baptisms for Vila Nova were read": [], "not found, for all children of the mill": [], '{"book": "CNT14/3/7", "targets": ["I12"]}': [],
        }.items():
            with self.subTest(text):
                self.assertEqual(es.names_in(text), names)

    def test_a_line_that_may_be_about_your_person_stays(self) -> None:
        for text in ("not found, for Papoila", "not found, for Rosa", "not found, for Rosa Maria Papoila", "not found, for Ivo Melro and Rosa Papoyla", "not found", "nothing about the miller"):
            with self.subTest(text):
                self.assertEqual(es.made_for_others(text, ["Rosa Papoila"]), [])
        self.assertEqual(es.made_for_others("not found, for Tomé Papoila", ["Rosa Papoila"]), ["Tomé Papoila"])

    def test_the_years_that_are_left(self) -> None:
        for text, left in {"1695-1705": "1706-1710", "1702-1705": "1700-1701 and 1706-1710", "1690-1709": "1710", "1690-1750": "", "2026-11-02, no years": "", "in 1702": ""}.items():
            with self.subTest(text):
                self.assertEqual(es.years_left(text, (1700, 1710)), left)

    def test_a_corrected_name_is_another_first_name_or_surname(self) -> None:
        def changed(old: str, new: str) -> bool:
            return bool(es.corrected_names(gm.parse_tree(gedcom(person("A", old, "F"))), gm.parse_tree(gedcom(person("A", new, "F")))))

        self.assertTrue(changed("Rosa /Papoila/", "Joana /Papoila/"))
        self.assertTrue(changed("Rosa /Papoila/", "Rosa /Trigueira/"))
        for new in ("Rosa /Papoyla/", "Rosa Maria /Papoila/", "Rosa /Papoila/"):
            self.assertFalse(changed("Rosa /Papoila/", new), new)
        self.assertFalse(changed("Unknown /Papoila/", "Rosa /Papoila/"))


if __name__ == "__main__":
    unittest.main()
