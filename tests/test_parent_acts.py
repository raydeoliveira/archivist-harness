"""Tests for `before search --gedcom`: which acts name the parents of somebody? All people are invented."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import acts_index as ai  # noqa: E402
import harness_io as hio  # noqa: E402
import printed_commands as pc  # noqa: E402
from test_acts import line  # noqa: E402
from test_preflight import GateCase, whole  # noqa: E402
from test_tree_check import family, person  # noqa: E402

JOANA = person("I1", "Joana /Papoila/", "F", "BIRT 1670", "DEAT 3 MAR 1712")
IVO = person("I2", "Ivo /Lagarto/", "M", "BIRT 1668")
ROSA = person("I3", "Rosa /Melro/", "F", "BIRT 1680")
RUI = person("I6", "Rui /Papoila/", "M", "BIRT 1666")


class ParentCase(GateCase):
    def notes(self, *records: str, who: str = "@I1@", expected: str = "GO", **more) -> str:
        """The answer of the gate for one person of a tree. Every command in it must work as it is printed."""
        tree = self.file("tree.ged", whole(*records)) if records else None
        result = self.before("search", expected, register="CNT14/3/7", years="1660-1680", person=[who], **({"gedcom": str(tree)} if tree else {}), **more)
        self.answer = result
        for command in re.findall(r"archivist [a-z-]+ .*$", "\n".join(reason["text"] for reason in result["reasons"]), re.MULTILINE):
            self.assertEqual(pc.problem_with(command), "", command)
        return "\n".join(reason["text"] for reason in result["reasons"])


class LaterWeddingTests(ParentCase):
    def test_the_next_wedding_of_the_husband_is_named(self) -> None:
        text = self.notes(JOANA, IVO, ROSA, family("F1", "I2", "I1", wedding="4 MAY 1690"), family("F2", "I2", "I3", wedding="9 NOV 1714"))
        self.assertIn("The tree has no parents of @I1@ Joana Papoila. The baptism is not the only act that names them.", text)
        self.assertIn("Wedding of @I1@ Joana Papoila with @I2@ Ivo Lagarto (@F1@, 4 MAY 1690). A wedding usually names the parents of both.", text)
        self.assertIn("@I2@ Ivo Lagarto married again, with @I3@ Rosa Melro (@F2@, 9 NOV 1714). The act of a widower names the dead wife, sometimes with her parents.", text)

    def test_an_earlier_wedding_of_the_husband_does_not_help(self) -> None:
        text = self.notes(JOANA, IVO, ROSA, family("F1", "I2", "I1", wedding="4 MAY 1690"), family("F2", "I2", "I3", wedding="9 NOV 1688"))
        self.assertNotIn("Rosa Melro", text)

    def test_the_death_shows_the_order_when_the_first_wedding_has_no_date(self) -> None:
        for wedding, told in {"9 NOV 1714": "married again, with @I3@ Rosa Melro", "9 NOV 1711": "also married @I3@ Rosa Melro (@F2@, 9 NOV 1711). Was that later?", "": "Was that later?"}.items():
            self.assertIn(told, self.notes(JOANA, IVO, ROSA, family("F1", "I2", "I1"), family("F2", "I2", "I3", wedding=wedding)), wedding)

    def test_all_own_weddings_count_also_the_first(self) -> None:
        """The parents of a man may stand only in his first wedding, with another wife."""
        text = self.notes(JOANA, IVO, ROSA, family("F2", "I2", "I3", wedding="9 NOV 1714"), family("F1", "I2", "I1", wedding="4 MAY 1690"), who="@I2@")
        self.assertRegex(text, r"with @I1@ Joana Papoila \(@F1@, 4 MAY 1690\)\.[^\n]*\nWedding of @I2@ Ivo Lagarto with @I3@ Rosa Melro \(@F2@, 9 NOV 1714\)\.")

    def test_a_person_without_any_wedding(self) -> None:
        self.assertIn("A wedding of @I1@ Joana Papoila, which the tree does not have.", self.notes(JOANA))

    def test_a_family_with_one_parent_is_no_wedding(self) -> None:
        text = self.notes(JOANA, IVO, family("F1", "I2", "I1", wedding="4 MAY 1690"), family("F2", "I2", ""), family("F3", "", "I1"))
        self.assertNotIn("without a name", text)
        self.assertEqual(text.count("Wedding of"), 1)
        self.assertIn("with somebody without a name (@F3@, 9 NOV 1714)", self.notes(JOANA, family("F3", "", "I1", wedding="9 NOV 1714")))


class RelativeTests(ParentCase):
    def test_brothers_and_sisters_of_a_family_without_parents(self) -> None:
        text = self.notes(JOANA, RUI, ROSA, family("F5", "", "", "I1", "I6"), family("F6", "I6", "I3", wedding="7 JUN 1695"))
        self.assertIn("Brothers and sisters: @I6@ Rui Papoila, born 1666, married 7 JUN 1695. Their baptisms and weddings may name the same parents.", text)

    def test_a_parent_called_unknown_is_missing(self) -> None:
        nobody, father = person("I8", "Unknown //", "F"), person("I7", "Bras /Papoila/", "M", "BIRT 1640")
        self.assertIn("The tree has no mother of @I1@ Joana Papoila.", self.notes(JOANA, father, nobody, family("F5", "I7", "I8", "I1")))

    def test_when_only_the_mother_is_missing(self) -> None:
        father, second = person("I7", "Bras /Papoila/", "M", "BIRT 1640"), person("I9", "Luisa /Dourado/", "F", "BIRT 1650")
        text = self.notes(JOANA, RUI, father, second, family("F5", "I7", "", "I1"), family("F6", "I7", "", "I6"), family("F7", "I7", "I9", wedding="2 JUN 1690"))
        self.assertIn("The tree has no mother of @I1@ Joana Papoila.", text)
        self.assertIn("Brothers and sisters: @I6@ Rui Papoila", text)
        self.assertIn("The father, @I7@ Bras Papoila, married @I9@ Luisa Dourado (@F7@, 2 JUN 1690). Is this the mother? If not, the act of a later wedding names the dead wife.", text)
        self.assertNotIn("without a name", text)

    def test_with_both_parents_nothing_is_said(self) -> None:
        text = self.notes(JOANA, person("I7", "Bras /Papoila/", "M", "BIRT 1640"), person("I8", "Ana /Pisco/", "F", "BIRT 1645"), family("F5", "I7", "I8", "I1", wedding="1660"))
        self.assertNotIn("The tree has no", text)
        self.assertNotIn("Wedding of", text)


class NameTests(ParentCase):
    def test_the_name_goes_into_the_task_and_the_id_into_the_same_call_again(self) -> None:
        self.notes(JOANA, who="I1")
        self.assertIn("for Joana Papoila @I1@", self.answer["next"][0])
        self.assertIn("RESULT, for Joana Papoila @I1@", self.answer["next"][1])
        log = self.vault / "Negative_Searches.md"
        log.write_text(log.read_text(encoding="utf-8") + "| 2026-12-01 | CNT14/3/7 | 1660-1680, pictures 1-9 | full size | not found, for Joana Papoila @I1@ | - |\n", encoding="utf-8")
        self.assertIn("for a person you look for", self.notes(JOANA, expected="STOP"))
        self.assertIn("--person @I1@", self.answer["next"][-1])

    def test_the_lists_of_acts_are_searched_by_the_name(self) -> None:
        (self.vault / "page_index" / "CNT14_3_7.tsv").write_text(ai.HEADER.format(book="CNT14/3/7") + line(day="3 MAY 1670", person="Joanna", father="Bras Papoyla", mother="Ana") + "\n", encoding="utf-8")
        self.assertIn("In the list of acts: picture 12, left, act 1: baptism of Joanna", self.notes(JOANA))

    def test_a_name_leads_to_the_ids(self) -> None:
        namesake = person("I5", "Joanna /Papoyla/", "F", "BIRT 1702")
        text = self.notes(namesake, JOANA, RUI, who="Joana Papoila")
        self.assertIn("In the tree Joana Papoila can be: @I1@ Joana Papoila, born 1670; @I5@ Joanna Papoyla, born 1702. Give the right ID as --person", text)
        self.assertIn("The tree has nobody called Zita Cotovia.", self.notes(JOANA, who="Zita Cotovia"))

    def test_of_many_namesakes_those_near_the_years_come_first(self) -> None:
        many = [person(f"M{n}", "Joana /Papoila/", "F", f"BIRT {year}") for n, year in enumerate((1450, 1500, 1550, 1600, 1620, 1630, 1640, 1650, 1662))]
        text = self.notes(*many, JOANA, who="Joana Papoila")
        self.assertRegex(text, r"can be: @M8@ Joana Papoila, born 1662; .*; and 4 more\.")
        self.assertNotIn("born 1500", text)
        self.assertIn("In the tree Joana can be: @M8@", self.notes(*many, who="Joana"))

    def test_people_who_may_be_living_stay_out(self) -> None:
        child, mother = person("I10", "Joana /Papoila/", "F", "BIRT 1990"), person("I11", "Zita /Pisco/", "F", "BIRT 1960")
        records = (child, mother, family("F1", "", "I11", "I10"))
        text = self.notes(*records, who="@I10@")
        self.assertIn("By the dates in the tree @I10@ may be living, so the name and the family stay out of this answer.", text)
        for private in ("Joana", "Zita", "@I11@", "1990", "1960"):
            self.assertNotIn(private, "\n".join([text, *self.answer["next"]]))
        self.assertNotIn("@I10@", self.notes(*records, who="Joana Papoila"))
        self.assertNotIn("Joana", self.notes(*records, who="Rosa Melro @I10@"))

    def test_a_number_without_its_tree_works_as_before_with_a_hint(self) -> None:
        for number in ("@I1@", "I1"):
            self.assertRegex(self.notes(who=number), f"{number} is only a number, and the lists of acts .* --person '?{number}'? --gedcom FILE")
        for name in ("Joana Papoila @I1@", "@I1@ Joana Papoila", "Joana Papoila"):
            self.assertNotIn("only a number", self.notes(who=name))

    def test_the_id_may_stand_beside_the_name(self) -> None:
        """The gate writes both into the question of the task, and the next reader copies them."""
        for who in ("Joana Papoila @I1@", "@I1@ Joana Papoila", "Joanna Papoyla I1"):
            self.assertIn("The tree has no parents of @I1@ Joana Papoila.", self.notes(JOANA, who=who))
            self.assertIn(f"for {who}", self.answer["next"][0])

    def test_a_number_that_does_not_fit_stops(self) -> None:
        self.assertIn("Not in this tree: @I99@.", self.notes(JOANA, who="@I99@", expected="STOP"))
        self.assertIn("--person NAME", self.answer["next"][0])
        self.assertIn("In this tree @I1@ is Joana Papoila, and you wrote Rui Papoila. One of the two is wrong", self.notes(JOANA, who="Rui Papoila @I1@", expected="STOP"))
        self.assertIn(f"--person {hio.quoted('Rui Papoila')}", self.answer["next"][0])


if __name__ == "__main__":
    unittest.main()
