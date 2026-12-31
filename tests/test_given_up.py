"""Tests for dates that the notes gave up. The people are invented."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import gedcom_model as gm  # noqa: E402
import given_up as gu  # noqa: E402
import tree_rules as tr  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402


def tree(note: str, *events: str, wedding: str = "5 JUN 1690", family_note: str = "") -> gm.Tree:
    return gm.parse_tree(gedcom(
        person("A", "Tomé /Papoila/", "M", "BIRT 1670", "DEAT 1740"), person("M", "Zita /Melra/", "F", "BIRT 1672", "DEAT 1741"),
        person("B", "Rosa /Papoila/", "F", *events, *([f"+1 NOTE {note}"] if note else [])),
        family("F", "A", "M", "B", wedding=wedding, extra=(f"1 NOTE {family_note}",) if family_note else ()),
    ))


class GivenUpTests(unittest.TestCase):
    def back(self, note: str, before: str, after: str) -> list[str]:
        return [step.note for step in gu.steps_back(tree(note, *([before] if before else [])), tree(note, after))]

    def test_going_back_is_noticed(self) -> None:
        for note in (
            "Rosa was born on 3 May 1700, not 4 May 1700.", "The old date, 4 May 1700, was read from a copy.", "Corrected from 4 MAY 1700 to 3 MAY 1700.", "Birth 1700-05-03 instead of 1700-05-04.",
            "4 May 1700 was wrong.", "The act of 4 May 1700 is that of Rita, another child.", "The baptism of 4 May 1700 is that of her brother Ivo.", "4 May 1700 is the day of her baptism.",
            "The date of 4 May 1700 belongs to a Rosa of Vila Nova.", "Nasceu a 3 de maio de 1700, e não a 4 de maio de 1700.", "The act of 4 May 1700 at Vila Nova is for a widow of that name.",
        ):
            with self.subTest(note):
                self.assertEqual(len(self.back(note, "BIRT 3 MAY 1700", "BIRT 4 MAY 1700")), 1)
        self.assertEqual(self.back("Her birth is undated, not 4 May 1700.", "", "BIRT 4 MAY 1700"), ["Her birth is undated, not 4 May 1700."])
        self.assertEqual(self.back("The act is hard to read. The year 1710 was wrong. See the next page.", "BIRT 1700", "BIRT ABT 1710"), ["The year 1710 was wrong."])

    def test_an_ordinary_correction_passes(self) -> None:
        for note in (
            "", "Rosa was born on 3 May 1700.", "Rosa was born on 3 May 1700, not 5 May 1700.", "The date under review was 4 May 1700.", "The act of 4 May 1700 names her father.", "She was not baptised at home. On 4 May 1700 she was brought to church.",
            "Her brother was born on 4 May 1700.", "4 May 1700 is the day of her birth.", "The year 1700 was wrong in an old list.",
        ):
            with self.subTest(note):
                self.assertEqual(self.back(note, "BIRT 3 MAY 1700", "BIRT 4 MAY 1700"), [])
        note = "4 May 1700 is the day of her baptism."
        self.assertEqual(self.back(note, "BAPM 3 MAY 1700", "BAPM 4 MAY 1700"), [])
        self.assertEqual(self.back("The estimate replaces 1750.", "", "DEAT 1750"), [])

    def standing(self, note: str, *events: str, wedding: str = "5 JUN 1690", family_note: str = "") -> list[tuple[str, str, str]]:
        return [(step.owner, step.event, step.date) for step in gu.still_standing(tree(note, *events, wedding=wedding, family_note=family_note))]

    def test_a_date_that_only_the_note_gave_up(self) -> None:
        for note in (
            "Rosa was born on 3 May 1700, not 4 May 1700.", "The act of 4 May 1700 is that of Rita, another child.", "4 May 1700 is the day of her baptism.", "Hard negative for 4 May 1700 in three books.",
            "The book has no entry on 4 May 1700.", "The search shows that no act exists for 4 May 1700.", "Não há assento de 4 de maio de 1700.", "Birth is undated, not 4 May 1700.",
        ):
            with self.subTest(note):
                self.assertEqual(self.standing(note, "BIRT 4 MAY 1700"), [("@B@", "birth", "4 MAY 1700")])
        self.assertEqual(self.standing("", family_note="They married on 5 June 1690, not 6 June 1690.", wedding="6 JUN 1690"), [("@F@", "wedding", "6 JUN 1690")])

    def test_a_date_that_stands(self) -> None:
        for note, event in (
            ("Rosa was born on 4 May 1700, not 3 May 1700.", "BIRT 4 MAY 1700"), ("There is no entry on 5 May 1700.", "BIRT 4 MAY 1700"), ("No burial was found. She was born on 4 May 1700.", "BIRT 4 MAY 1700"),
            ("The earlier date, 4 May 1700, is that of her baptism.", "BAPM 4 MAY 1700"), ("Her birth is 2 May 1700, not 4 May 1700.", "BAPM 4 MAY 1700"), ("Baptised at Fonte Errada, 4 May 1700.", "BAPM 4 MAY 1700"),
            ("Hard negative for 4 May 1700. A second look accepted the baptism of 4 May 1700.", "BAPM 4 MAY 1700"), ("Rather than guess, look again. 4 May 1700 it is.", "BIRT 4 MAY 1700"),
            ("That the act of 4 May 1700 is hers is an inference.", "BIRT 4 MAY 1700"), ("Rosa was not born on 4 May 1700.", "BIRT BEF 4 MAY 1700"),
        ):
            with self.subTest(note):
                self.assertEqual(self.standing(note, event), [])

    def test_the_copy_shows_a_date_that_was_given_up(self) -> None:
        today = 2461041
        private, copy = tr.Facts(tree("Rosa was not born on 4 May 1700.", "BIRT 4 MAY 1700"), today), tr.Facts(tree("", "BIRT 4 MAY 1700"), today)
        self.assertEqual([(pid, step.date) for pid, step in gu.shown_in(private, copy).items()], [("@B@", "4 MAY 1700")])
        self.assertEqual(gu.shown_in(private, tr.Facts(tree("", "BIRT 1700"), today)), {})
        couple = tr.Facts(tree("", family_note="They married on 5 June 1690, not 6 June 1690.", wedding="6 JUN 1690"), today)
        self.assertEqual([step.date for step in gu.shown_in(couple, tr.Facts(tree("", wedding="6 JUN 1690"), today)).values()], ["6 JUN 1690"])

    def test_the_wedding_of_a_couple(self) -> None:
        def back(before: gm.Tree, after: str) -> list[tuple]:
            return [(step.owner, step.people, step.event, step.date) for step in gu.steps_back(before, tree("", wedding=after))]

        note = "They married on 5 June 1690, not 6 June 1690."
        self.assertEqual(back(tree("", family_note=note), "6 JUN 1690"), [("@F@", ("@A@", "@M@"), "wedding", "6 JUN 1690")])
        self.assertEqual(back(tree("", family_note=note), "7 JUN 1690"), [])
        self.assertEqual(back(tree(""), "6 JUN 1690"), [])
        on_her_card = tree("")
        on_her_card.people["@M@"].texts.append(note)
        self.assertEqual(len(back(on_her_card, "6 JUN 1690")), 1)

    def test_only_the_sentence_is_shown(self) -> None:
        note = "One. " * 60 + "Rosa was born on 3 May 1700, not 4 May 1700. " + "Two. " * 60
        self.assertEqual(self.back(note, "BIRT 3 MAY 1700", "BIRT 4 MAY 1700"), ["Rosa was born on 3 May 1700, not 4 May 1700."])
        long = "Rosa " + "of the old mill and the new one " * 20 + "was born on 3 May 1700, not 4 May 1700."
        shown = self.back(long, "BIRT 3 MAY 1700", "BIRT 4 MAY 1700")[0]
        self.assertTrue(shown.startswith("… ") and shown.endswith("not 4 May 1700.") and len(shown) < 230, shown)


if __name__ == "__main__":
    unittest.main()
