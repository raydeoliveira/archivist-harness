"""Tests for the comparison of a public copy with its private tree. All families are invented."""
from datetime import date
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import gedcom_model as gm  # noqa: E402
import public_copy as pc  # noqa: E402
import readback as rb  # noqa: E402
import tree_rules as tr  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402

TODAY = gm.day_of(date(2026, 1, 1))
NOTHING = {"parents": {}, "partners": {}}


def facts_of(*records: str) -> tr.Facts:
    return tr.Facts(gm.parse_tree(gedcom(*records)), TODAY)


def relatives_left_out(private: tr.Facts, copy: tr.Facts) -> dict[str, dict[str, list[str]]]:
    return pc.relatives_left_out(private, copy, rb.same_people(private, copy))


class PublicCopyTests(unittest.TestCase):
    def test_two_people_of_one_name_and_day_are_told_apart(self) -> None:
        private = facts_of(person("I1", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700", "DEAT 1760"), person("I2", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700"), person("I3", "Rosa /Melro/", "F"))
        copy = facts_of(person("P7", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700"), person("P8", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700", "DEAT 1760"), person("I3", "Tecla /Melro/", "F"))
        self.assertEqual(rb.same_people(private, copy), {"@I1@": "@P8@", "@I2@": "@P7@"})

    def test_relatives_who_may_be_living_are_not_missed(self) -> None:
        child = person("C", "Rosa /Papoila/", "F", "BIRT 1921", "DEAT 1980")
        private = facts_of(child, person("T", "Hélder /Papoila/", "M", "BIRT 1935"), family("F", "T", "C"))
        self.assertEqual(relatives_left_out(private, facts_of(child)), NOTHING)

    def test_parents_without_a_name_are_not_missed(self) -> None:
        child = person("C", "Rosa /Papoila/", "F", "BIRT 1701")
        private = facts_of(child, person("T", "//", "M", "BIRT 1670"), family("F", "T", "", "C"))
        self.assertEqual(relatives_left_out(private, facts_of(child)), NOTHING)

    def test_one_parent_in_the_copy_is_enough(self) -> None:
        people = person("C", "Rosa /Papoila/", "F", "BIRT 1701"), person("T", "Tomé /Papoila/", "M", "BIRT 1670")
        private = facts_of(*people, person("Z", "Zita /Melro/", "F"), family("F", "T", "Z", "C"))
        self.assertEqual(relatives_left_out(private, facts_of(*people, family("F", "T", "", "C"))), {"parents": {}, "partners": {"@T@": ["Zita Melro"]}})

    def test_a_second_card_with_the_parents_is_enough(self) -> None:
        one, two = person("I1", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700"), person("I2", "Ivo /Papoila/", "M", "BIRT 3 MAR 1700")
        father = person("T", "Tomé /Papoila/", "M", "BIRT 1670")
        private = facts_of(one, two, father, family("F", "T", "", "I1"))
        copy = facts_of(one.replace("I1", "P1"), two.replace("I2", "P2"), father, family("F", "T", "", "P2"))
        self.assertEqual(relatives_left_out(private, copy), NOTHING)


class ShownHereTests(unittest.TestCase):
    """A note that says who "is shown here" must fit the file it goes with."""

    BOTH, FATHER, MARRIED = family("F", "T", "Z", "C"), family("F", "T", "", "C"), family("G", "H", "C")

    def wrong(self, note: str, *families: str) -> dict[str, str]:
        rosa = person("C", "Rosa /Papoila/", "F", "BIRT 1701", *(["+1 NOTE " + note] if note else []))
        return pc.notes_that_do_not_fit(facts_of(
            rosa, person("T", "Tomé Luís /Papoila/", "M", "BIRT 1670"), person("Z", "Zita /Melro/", "F", "BIRT 1672"), person("H", "Ivo /Cotovia/", "M", "BIRT 1699"), *families,
        ))

    def test_whoever_is_shown_here_stands_on_the_card(self) -> None:
        zita = "Open question. So Zita Melro, who is shown here, is probably not her mother."
        self.assertEqual(self.wrong(zita, self.FATHER), {"@C@": "So Zita Melro, who is shown here, is probably not her mother."})
        self.assertEqual(self.wrong(zita, self.BOTH), {})
        self.assertEqual(self.wrong("Tomé Papoila, who is shown here, was a miller.", self.FATHER), {})
        self.assertEqual(self.wrong("The father shown here is not certain.", self.FATHER), {})
        self.assertIn("@C@", self.wrong("The father shown here is not certain."))
        self.assertIn("@C@", self.wrong("The mother shown here is not certain.", self.FATHER))

    def test_whoever_is_not_shown_here_does_not_stand_there(self) -> None:
        for note in ("Her parents are not proved, so none are shown here.", "That is why no parents are shown here.", "Her father isn't proved. He isn't shown here."):
            self.assertEqual(self.wrong(note), {}, note)
            self.assertIn("@C@", self.wrong(note, self.FATHER), note)
        for name, fits in (("Rui Cotovia", True), ("Ivo Cotovia", False)):
            self.assertEqual(self.wrong(f"Her husband was a certain {name}. It is not settled which one, so he is not shown here.", self.MARRIED) == {}, fits, name)

    def test_other_sentences_are_left_alone(self) -> None:
        for note in ("The Rosa who is shown here married in 1720.", "About Zita Melro: her parents are not proved, so none are shown here.", "The act is shown here."):
            self.assertEqual(self.wrong(note, self.BOTH), {}, note)

    def test_in_a_note_on_a_couple_the_father_is_the_husband(self) -> None:
        for wife_only, wrong in ((False, False), (True, True)):
            couple = family("F", "" if wife_only else "T", "Z", "C") + "\n1 NOTE The father shown here is not certain."
            self.assertEqual("@F@" in self.wrong("", couple), wrong)

    def test_notes_of_people_who_may_be_living_are_not_repeated(self) -> None:
        self.assertEqual(pc.notes_that_do_not_fit(facts_of(person("L", "Graça /Cotovia/", "F", "BIRT 1950", "+1 NOTE The father shown here is not certain."))), {})


if __name__ == "__main__":
    unittest.main()
