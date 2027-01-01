"""Tests for the doubts in the notes of a tree. All families are invented."""
from datetime import date
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import doubts  # noqa: E402
import gedcom_model as gm  # noqa: E402
import readback as rb  # noqa: E402
import tree_rules as tr  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402

TODAY = gm.day_of(date(2026, 1, 1))


def facts_of(*records: str) -> tr.Facts:
    return tr.Facts(gm.parse_tree(gedcom(*records)), TODAY)


def left_out(private: tr.Facts, copy: tr.Facts) -> dict[str, str]:
    return doubts.left_out(private, copy, rb.same_people(private, copy))


class DoubtTests(unittest.TestCase):
    def test_words_of_doubt_in_two_languages(self) -> None:
        for text in (
            "Not yet proved.", "The link is unproven", "The conflict is not settled", "On hold until the act of 1725 is read", "Kept as disputed", "He may be the son of Tomé",
            "A possible twin", "A candidate only", "Do not link", "This burial belongs to another person.", "There were two men of this name", "Two women with the same name lived here",
            "pai em suspenso", "Há dúvidas sobre a mãe", "du\u0301vida", "filiação por provar", "ainda não foi confirmado", "É outra pessoa", "dois homens deste nome", "um homónimo",
            "possível filho", "provavelmente irmão", "conflito de datas",
        ):
            with self.subTest(text):
                self.assertTrue(doubts.doubt_in(text))

    def test_a_settled_doubt_is_no_doubt(self) -> None:
        for text in (
            "There is no doubt about the father.", "No conflict with the burial.", "The conflict was settled by the burial of 1750.", "No longer on hold.", "undisputed",
            "Read the page again as soon as possible.", "It was not possible to read the leaf.", "sem dúvida filho de Tomé", "não foi possível ler", "The mother signs. Image 12.",
        ):
            with self.subTest(text):
                self.assertEqual(doubts.doubt_in(text), "")

    def test_the_sentence_with_the_doubt_is_shown(self) -> None:
        text = "Baptism of 3 May 1700, f. 24v. Godfather was the miller. The mother is uncertain; the priest left a gap."
        self.assertEqual(doubts.doubt_in(text), "The mother is uncertain; the priest left a gap.")
        self.assertEqual(doubts.doubt_in("He was a miller. The father is disputed. Read the act. Ask for a better picture."), "The father is disputed. Read the act. Ask for a better picture.")
        long = doubts.doubt_in("word " * 80 + "the father is disputed " + "word " * 80)
        self.assertIn("the father is disputed", long)
        self.assertLessEqual(len(long), doubts.WIDTH + 1)

    def test_a_date_on_hold_is_a_doubt(self) -> None:
        facts = facts_of(person("A", "Tomé /Papoila/", "M", "BIRT 1670", "+1 DEAT", "+2 _DISPUTED_DATE 9 JAN 1740"))
        self.assertEqual(doubts.of_person(facts, "@A@"), ["DEAT 9 JAN 1740 is on hold."])

    def test_nothing_is_returned_for_people_who_may_be_living(self) -> None:
        people = person("L", "Graça /Cotovia/", "F", "BIRT 1990"), person("T", "Hélder /Cotovia/", "M", "BIRT 1960")
        private = facts_of(people[0] + "\n1 NOTE The father is disputed.", people[1], family("F", "T", "", "L", extra=("1 NOTE Not proved.",)))
        self.assertEqual(doubts.of_person(private, "@L@"), [])
        self.assertEqual(doubts.of_family(private, private.tree.families["@F@"]), [])
        self.assertEqual(left_out(private, facts_of(*people, family("F", "T", "", "L"))), {})

    def test_a_copy_with_other_record_numbers_is_matched_by_name_and_date(self) -> None:
        private = facts_of(person("I1", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700", "+1 NOTE The baptism of 1700 may belong to another man."),
                           person("I2", "Ivo /Papoila/", "M", "BIRT 9 JUN 1705"))
        copy = facts_of(person("P7", "Ivo /Papoila/", "M", "BIRT 9 JUN 1705"), person("P8", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700"))
        self.assertEqual(list(left_out(private, copy)), ["@P8@"])

    def test_a_doubt_about_a_link_that_the_copy_does_not_show_is_not_lost(self) -> None:
        ivo, tome = person("I", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700"), person("T", "Tomé /Papoila/", "M", "BIRT 1670")
        private = facts_of(ivo + "\n1 NOTE The father is disputed.", tome, family("F", "T", "", "I"))
        self.assertEqual(list(left_out(private, facts_of(ivo, tome, family("F", "T", "", "I")))), ["@I@"])
        self.assertEqual(left_out(private, facts_of(ivo, tome)), {})
        self.assertEqual(left_out(private, facts_of(ivo + "\n1 NOTE Father not proved.", tome, family("F", "T", "", "I"))), {})

    def test_a_doubt_about_a_year_that_the_copy_does_not_show_is_not_lost(self) -> None:
        note = "+1 NOTE Perhaps the Ivo Papoila who was buried in 1760. The act of 1761 names no wife."
        private = facts_of(person("I", "Ivo /Papoila/", "M", "BIRT BEF 1700", "BURI 5 MAY 1760", note))
        for shown, lost in (("BURI 5 MAY 1760", True), ("BURI BET 1755 AND 1765", True), ("BURI AFT 1759", False), ("BURI 1750", False)):
            with self.subTest(shown):
                self.assertEqual("@I@" in left_out(private, facts_of(person("I", "Ivo /Papoila/", "M", "BIRT BEF 1700", shown))), lost)


if __name__ == "__main__":
    unittest.main()
