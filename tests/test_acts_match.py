"""Tests for the comparison of lists of acts with a tree and with the empty searches. All people are invented."""
from datetime import date
from pathlib import Path
import re
import shutil
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import acts_index as ai  # noqa: E402
import acts_match as am  # noqa: E402
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import init_vault as iv  # noqa: E402
import printed_commands as pc  # noqa: E402
from test_acts import BOOK, ListCase, line  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402

THIS_YEAR = date.today().year
TREE = (
    person("I1", "Brás /Melro/", "M", "BIRT 4 JAN 1670"), person("I2", "Rosa /Papoila/", "F"),
    person("I3", "Ivo /Melro/", "M", "BIRT 2 FEB 1698"), person("I4", "Zita /Melro/", "F"), person("I5", "Tomé /Lagarto/", "M"),
    person("I6", "Rui /Cotovia/", "M", "BIRT ABT 1660"), person("I7", "Inês /Ventoinha/", "F"),
    family("F1", "I1", "I2", "I3", "I4", wedding="1695"), family("F2", "I5", "I4"), family("F3", "I6", "I7", wedding="9 JUN 1690"),
)


def wedding(person: str, partner: str, day: str = "11 NOV 1722", **more: str) -> str:
    return line(**({"kind": "wedding", "day": day, "father": "", "mother": "", "person": person, "partner": partner} | more))


def burial(person: str, day: str = "9 JUN 1730", **more: str) -> str:
    return line(**({"kind": "burial", "day": day, "father": "", "mother": "", "person": person} | more))


class MatchCase(ListCase):
    def match(self, *lines: str, tree: tuple = TREE, code: int = 0, options: tuple = ()) -> str:
        """The answer about these acts. Every command in it must work as it is printed."""
        self.list_of(*lines)
        self.tree = self.vault / "tree.ged"
        self.tree.write_bytes(gedcom(*tree))
        got, text = self.acts("match", "--gedcom", str(self.tree), *options)
        self.assertEqual(got, code, text)
        for command in re.findall(r"archivist [a-z-]+ .*$", text, re.MULTILINE):
            self.assertEqual(pc.problem_with(command), "", command)
            self.assertIn(f"--vault {hio.quoted(str(self.vault))}", command)
        return text

    def group(self, text: str, title: str) -> str:
        """The part of the answer under one title, or "" when it has no such group."""
        return next((part for part in text.split("\n\n") if part.startswith(title)), "")

    def known(self, *lines: str, tree: tuple = TREE) -> None:
        """All these acts stand in the tree already."""
        text = self.match(*lines, tree=tree)
        self.assertIn(f"In the tree already: {len(lines)}.", text)
        self.assertNotIn("Probable", text)
        self.assertNotIn("Possible", text)


class SecondSenseTests(MatchCase):
    """ "D.o" is mostly Diogo, and in some hands Domingos. The guide said so, and the program took every one for Diogo."""

    def couple(self, number: int, husband: str, wife: str, wedding: str = "1695") -> tuple[str, str, str]:
        h, w = f"H{number}", f"W{number}"
        return person(h, husband, "M", f"BIRT {1670 + number}"), person(w, wife, "F", f"BIRT {1675 + number}"), family(f"F{number}", h, w, wedding=wedding)

    def test_two_couples_fit_and_only_the_page_can_decide(self) -> None:
        act = line(person="Ana", father="D.o Melro", mother="Rosa Papoila", day="7 JUL 1703")
        diogo, domingos = self.couple(1, "Diogo /Melro/", "Rosa /Papoila/"), self.couple(2, "Domingos /Melro/", "Rosa /Papoila/")
        text = self.match(act, tree=(*diogo, *domingos))
        self.assertNotIn("Probable", text)
        item = self.group(text, "Possible")
        for words in ("@H1@ Diogo Melro", '"D.o" can be Domingos. Compare it with sure words of the same hand. So read, this fits as well:', "@H2@ Domingos Melro"):
            self.assertIn(words, item)
        for tree, name in ((diogo, "@H1@ Diogo Melro"), ((*diogo, *self.couple(2, "Domingos /Cotovia/", "Rosa /Ventoinha/")), "@H1@ Diogo Melro")):
            alone = self.match(act, tree=tree)
            self.assertIn(name, self.group(alone, "Probable (1)"))
            self.assertNotIn("can be", alone)

    def test_only_the_second_sense_fits(self) -> None:
        for father, mother, husband, wife, words in (
            ("D.o Melro", "Rosa Papoila", "Domingos /Melro/", "Rosa /Papoila/", '"D.o" can be Domingos.'),
            ("Brás Melro", "L.ca Papoila", "Brás /Melro/", "Luzia /Papoila/", '"L.ca" can be Luzia.'),
            ("Brás Mor.a", "Rosa Papoila", "Brás /Moura/", "Rosa /Papoila/", '"Mor.a" can be Moura.'),
            ("D.o Mor.a", "Rosa Papoila", "Domingos /Moura/", "Rosa /Papoila/", '"D.o" can be Domingos and "Mor.a" can be Moura.'),
            ("D.o Melro", "L.ca Papoila", "Domingos /Melro/", "Luzia /Papoila/", '"D.o" can be Domingos and "L.ca" can be Luzia.'),
        ):
            with self.subTest(father + " and " + mother):
                text = self.match(line(person="Ana", father=father, mother=mother, day="7 JUL 1703"), tree=self.couple(1, husband, wife))
                self.assertIn(f"{words} Compare it with sure words of the same hand. So read, this fits: A child, not in the tree yet, of @H1@", self.group(text, "Possible"))

    def test_two_answers_for_the_two_senses(self) -> None:
        """What the second reading is worth beside the first one: level, points and people of each."""
        first_only, second_only, both = "First.", "Told. So read, this fits: Second.", "First. Told. So read, this fits as well: Second."
        for first, second, expected in (
            ((am.PROBABLE, 3.0, "A"), (am.NOBODY, 9.0, "B"), (am.PROBABLE, first_only, "A")),
            ((am.KNOWN, 1.0, "A"), (am.PROBABLE, 9.0, "B"), (am.KNOWN, first_only, "A")),
            ((am.PROBABLE, 3.0, "A"), (am.PROBABLE, 3.0, "A"), (am.PROBABLE, first_only, "A")),
            ((am.PROBABLE, 3.0, "A"), (am.KNOWN, 1.0, "B"), (am.KNOWN, "Second. Told.", "B")),
            ((am.NOBODY, 5.0, ""), (am.PROBABLE, 1.0, "B"), (am.POSSIBLE, second_only, "B")),
            ((am.PROBABLE, 2.0, "A"), (am.PROBABLE, 2.5, "B"), (am.POSSIBLE, second_only, "B")),
            ((am.PROBABLE, 2.0, "A"), (am.PROBABLE, 2.25, "A"), (am.POSSIBLE, second_only, "A")),
            ((am.PROBABLE, 2.0, "A"), (am.PROBABLE, 2.25, "B"), (am.POSSIBLE, both, "AB")),
            ((am.PROBABLE, 4.0, "A"), (am.PROBABLE, 2.0, "B"), (am.POSSIBLE, both, "AB")),
            ((am.PROBABLE, 4.0, "A"), (am.PROBABLE, 1.75, "B"), (am.PROBABLE, first_only, "A")),
            ((am.POSSIBLE, 1.5, "A"), (am.POSSIBLE, 1.0, "B"), (am.POSSIBLE, both, "AB")),
            ((am.POSSIBLE, 1.5, "A"), (am.POSSIBLE, 0.75, "B"), (am.POSSIBLE, first_only, "A")),
        ):
            with self.subTest(first=first, second=second):
                found = am.Matcher._either(*(am.Hint(level, text, score, list(people)) for text, (level, score, people) in (("First.", first), ("Second.", second))), "Told.")
                self.assertEqual((found.level, found.text, "".join(found.people)), expected)

    def test_the_wedding_of_that_day_settles_the_sense(self) -> None:
        tree = (*self.couple(1, "Diogo /Melro/", "Rosa /Papoila/"), *self.couple(2, "Domingos /Melro/", "Rosa /Papoila/", wedding="11 NOV 1722"))
        self.known(wedding("D.o Melro", "Rosa Papoila"), tree=tree)
        self.known(wedding("D.o Melro", "Rosa Papoila"), tree=(*self.couple(1, "Diogo /Melro/", "Rosa /Papoila/", wedding="11 NOV 1722"), *self.couple(2, "Domingos /Melro/", "Rosa /Papoila/")))

    def test_the_day_of_the_child_settles_the_sense_too(self) -> None:
        tree = (*self.couple(1, "Diogo /Melro/", "Rosa /Papoila/"), *self.couple(2, "Domingos /Melro/", "Rosa /Papoila/")[:2], person("A", "Ana /Melro/", "F", "BIRT 7 JUL 1703"), family("F2", "H2", "W2", "A", wedding="1695"))
        text = self.match(line(person="Ana", father="D.o Melro", mother="Rosa Papoila", day="7 JUL 1703"), tree=tree)
        self.assertIn("In the tree already: 1.", text)
        self.assertIn("- @A@ Ana Melro, birth 7 JUL 1703. The act is a baptism", self.group(text, "Dates of the tree that name no source"))

    def test_every_form_in_the_table_of_the_guide_is_read_as_the_guide_says(self) -> None:
        """ "Jhoam" stood in the guide as João, and the program found nobody."""
        table = (ROOT / "docs" / "HANDWRITING_STEP_BY_STEP.md").read_text(encoding="utf-8").split("### Short forms")[1].split("\nAlways copy")[0]
        checked = 0
        for forms, meaning in re.findall(r"^\| ([^|]+) \| ([^|]+) \|", table, re.MULTILINE)[2:]:
            names = [name.strip() for name in re.split(r"[,/]", meaning)]
            if not all(re.fullmatch(r"[A-ZÁÉÍ]\w+", name) for name in names):
                continue  # a word such as "wife", or an ending
            forms = forms.replace("or `Fr` with a bar", "")  # nobody can type the bar
            written = re.findall(r"`([^`]+)`", forms)
            self.assertIn(len(names), (1, len(written)), forms)
            for form, name in zip(written, names if len(names) > 1 else names * len(written)):
                with self.subTest(form):
                    self.assertEqual(gm.name_key(f"{form} Melro").first, gm.name_key(name).first)
                checked += 1
        self.assertGreater(checked, 25)



class HintTests(MatchCase):
    def test_a_child_that_the_tree_does_not_have(self) -> None:
        text = self.match(line(person="Ana", father="Braz Mellro", mother="Roza Papoyla", day="7 JUL 1703"))
        self.assertIn("A child, not in the tree yet, of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@).", self.group(text, "Probable (1)"))
        self.assertIn("picture 12, left, act 1: baptism of Ana (parents: Braz Mellro and Roza Papoyla), 7 JUL 1703 (page_index/CNT14_3_7.tsv:11)", text)
        self.assertIn("These are hints.", text)
        self.assertIn("--register CNT14/3/7 --page m0012 --image FILE", text)

    def test_a_child_of_the_tree_gets_a_date(self) -> None:
        text = self.match(line())
        self.assertIn("@I4@ Zita Melro, child of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@). The tree has no date of the birth or the baptism.", self.group(text, "Probable (1)"))

    def test_what_the_tree_has_already_is_only_counted(self) -> None:
        self.known(line(person="Ivo", day="2 FEB 1698"), line(act="2", person="Ivo", day="20 FEB 1698"), wedding("Rui Cotovia", "Ines Ventoinha", "9 JUN 1690", act="3"))

    def test_another_date_is_shown_with_both_dates(self) -> None:
        text = self.match(line(person="Ivo", day="2 FEB 1699"), wedding("Rui Cotovia", "Ines Ventoinha", "9 JUN 1691", act="2"))
        self.assertIn("The tree has 2 FEB 1698 for the birth. One of the two dates may be misread.", text)
        self.assertIn("The tree has 9 JUN 1690 for the wedding. One of the two dates may be misread.", text)

    def test_a_brother_or_sister_of_the_same_name_is_another_child(self) -> None:
        text = self.match(line(person="Ivo", day="7 JUL 1705"))
        self.assertIn("A child, not in the tree yet, of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@). They have another child of this name: @I3@ Ivo Melro, born 2 FEB 1698.", text)

    def test_a_wedding_gives_a_date_and_names_the_parents(self) -> None:
        text = self.match(wedding("Thome Lagarto", "Zita Melra", father="Joao Lagarto", mother="Ana Pisco", partner_father="Bras Melro", partner_mother="Rosa Papoila"))
        found = self.group(text, "Probable (1)")
        self.assertIn("The wedding of @I5@ Tomé Lagarto and @I4@ Zita Melro (@F2@). The tree has no date of the wedding.", found)
        self.assertIn("The tree has no parents of @I5@ Tomé Lagarto. The act names Joao Lagarto and Ana Pisco.", found)
        self.assertNotIn("The tree has such a couple", found)

    def test_the_parents_that_a_wedding_names_may_stand_in_the_tree_already(self) -> None:
        more = (person("I8", "João /Lagarto/", "M", "BIRT 1660"), person("I9", "Ana /Pisco/", "F"), family("F8", "I8", "I9", wedding="1690"))
        text = self.match(wedding("Thome Lagarto", "Zita Melra", father="Joao Lagarto", mother="Ana Pisco"), tree=(*TREE, *more))
        self.assertIn("The tree has such a couple: @I8@ João Lagarto and @I9@ Ana Pisco (@F8@).", text)

    def test_the_wedding_of_a_child_that_has_no_marriage_in_the_tree(self) -> None:
        text = self.match(wedding("Ivo Melro", "Luisa Ventoinha", father="Bras Melro", mother="Rosa Papoila", partner_father="Rui Ventoinha", partner_mother="Ana"))
        self.assertIn("The husband is @I3@ Ivo Melro, child of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@). The tree has no marriage of this child.", self.group(text, "Probable (1)"))

    def test_the_wedding_of_a_child_with_another_marriage(self) -> None:
        text = self.match(wedding("Rui Dourado", "Zita Melro", partner_father="Bras Melro", partner_mother="Rosa Papoila"))
        self.assertIn("The wife is @I4@ Zita Melro, child of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@). The tree has another marriage, with @I5@ Tomé Lagarto.", text)

    def test_another_first_name_is_a_question_when_all_the_rest_agrees(self) -> None:
        text = self.match(wedding("Rui Lagarto", "Zita Melro", partner_father="Bras Melro", partner_mother="Rosa Papoila"))
        self.assertIn("The wedding of @I4@ Zita Melro and @I5@ Tomé Lagarto (@F2@). The act calls the husband Rui Lagarto. Was a first name misread, or is it another marriage?", text)
        tree = (*TREE[:-2], family("F2", "I5", "I4", wedding="11 NOV 1722"), TREE[-1])
        text = self.match(wedding("Rui Lagarto", "Zita Melro", partner_father="Bras Melro", partner_mother="Rosa Papoila"), tree=tree)
        self.assertIn("The act calls the husband Rui Lagarto. Was a first name misread", self.group(text, "Probable (1)"))
        text = self.match(wedding("Thome Lagarto", "Ana Melro", partner_father="Bras Melro", partner_mother="Rosa Papoila"), tree=tree)
        self.assertIn("The act calls the wife Ana Melro. Was a first name misread", self.group(text, "Probable (1)"))

    def test_two_sisters_who_married_on_one_day_are_two_weddings(self) -> None:
        tree = (*TREE[:-2], family("F2", "I5", "I4", wedding="11 NOV 1722"), TREE[-1])
        text = self.match(wedding("Rui Dourado", "Ana Melro", partner_father="Bras Melro", partner_mother="Rosa Papoila"), wedding("Thome Pisco", "Ines Melro", act="2", partner_father="Bras Melro", partner_mother="Rosa Papoila"), tree=tree)
        self.assertEqual(self.group(text, "Probable (2)").count("The wife is a child, not in the tree yet, of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@)."), 2)
        self.assertNotIn("misread, or", text)

    def test_a_later_wedding_is_known_by_the_dead_wife_or_husband(self) -> None:
        text = self.match(
            wedding("Rui Cotovia", "Ana Pisco", "9 JUN 1700", remark="widower of Ignes Ventoinha"),
            wedding("Ivo Dourado", "Rosa Papoila", "9 JUN 1715", act="2", partner_father="Tome Papoila", partner_mother="Ana Lagarto", remark="she is the widow of Braz Melro"),
        )
        found = self.group(text, "Probable (2)")
        self.assertIn("A later wedding: the act names Ignes Ventoinha as the dead wife of Rui Cotovia, and the tree has the couple @I6@ Rui Cotovia and @I7@ Inês Ventoinha (@F3@). The tree has no other marriage of this person.", found)
        self.assertIn("the tree has the couple @I2@ Rosa Papoila and @I1@ Brás Melro (@F1@). The tree has no other marriage of this person. The tree has no parents of @I2@ Rosa Papoila. The act names Tome Papoila and Ana Lagarto.", found)

    def test_both_halves_of_a_couple_are_shown_and_the_weaker_one_is_marked(self) -> None:
        more = (person("I8", "Tomé /Lagarto/", "M"), person("I9", "Ana /Pisco/", "F"), family("F8", "I8", "I9"))
        text = self.match(wedding("Ivo Melro", "Luisa Lagarta", father="Bras Melro", mother="Rosa Papoila", partner_father="Thome Lagarto", partner_mother="Anna Pisca"), tree=(*TREE, *more))
        self.assertIn("The tree has no marriage of this child. Less sure: The wife is a child, not in the tree yet, of @I8@ (possibly living) and @I9@ (possibly living) (@F8@).", self.group(text, "Probable (1)"))

    def test_a_name_that_nobody_could_read_does_not_hide_the_other_half(self) -> None:
        text = self.match(wedding("Ivo Melro", "[..] Ventoinha", father="Bras Melro", mother="Rosa Papoila"), burial("huma criança", father="Bras Melro", mother="Rosa Papoila", day="9 JUN 1702", act="2"))
        self.assertIn("The husband is @I3@ Ivo Melro, child of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@).", self.group(text, "Probable (1)"))
        self.assertIn("A child of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@). The list has no name of the child that can be compared.", self.group(text, "Possible"))

    def test_the_name_of_the_father_behind_a_first_name_is_no_second_child(self) -> None:
        tree = (*TREE[:7], person("I8", "Tomé /Melro/", "M"), family("F1", "I1", "I2", "I3", "I8", wedding="1695"))
        text = self.match(wedding("Rui Thome", "Luisa Ventoinha", father="Bras Melro", mother="Rosa Papoila"), tree=tree)
        self.assertIn("The husband is a child, not in the tree yet, of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@).", text)

    def test_a_burial_with_the_husband_or_the_wife(self) -> None:
        text = self.match(burial("Rosa Papoila", partner="Bras Melro"))
        self.assertIn("@I2@ Rosa Papoila, wife of @I1@ Brás Melro (@F1@). The tree has no date of the death or the burial.", self.group(text, "Probable (1)"))

    def test_a_burial_far_from_the_death_in_the_tree_may_be_another_couple(self) -> None:
        tree = (person("I1", "Brás /Melro/", "M", "BIRT 4 JAN 1670", "DEAT 5 MAY 1712"), *TREE[1:])
        text = self.match(burial("Bras Melro", partner="Rosa Papoila"), tree=tree)
        self.assertIn("The tree has 5 MAY 1712 for the death. This may be another couple with the same names.", self.group(text, "Possible"))
        self.known(burial("Bras Melro", "7 MAY 1712", partner="Rosa Papoila"), tree=tree)

    def test_the_burial_of_a_child_is_not_given_to_a_sister_who_married_later(self) -> None:
        tree = (*TREE[:-2], family("F2", "I5", "I4", wedding="1722"), TREE[-1])
        text = self.match(burial("Zita", "1 AUG 1704", father="Bras Melro", mother="Rosa Papoila"), tree=tree)
        self.assertIn("A child, not in the tree yet, of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@). They have another child of this name: @I4@ Zita Melro, no birth date.", text)

    def test_two_children_of_one_name_are_both_shown(self) -> None:
        more = (person("I8", "Ivo /Melro/", "M", "BIRT 1 MAR 1701"),)
        tree = (*TREE[:7], *more, family("F1", "I1", "I2", "I3", "I8", wedding="1695"))
        text = self.match(burial("Ivo", "1 AUG 1704", father="Bras Melro", mother="Rosa Papoila"), tree=tree)
        found = self.group(text, "Possible")
        self.assertIn("@I3@ Ivo Melro, born 2 FEB 1698; @I8@ Ivo Melro, born 1 MAR 1701. Which of them is it?", found)

    def test_a_second_first_name_makes_no_other_child_of_this_name(self) -> None:
        tree = (*TREE[:3], person("I4", "Zita Ana /Melro/", "F"), *TREE[4:])
        self.assertNotIn("another child of this name", self.match(line(person="Ana", day="7 JUL 1703"), tree=tree))

    def test_a_missing_mother_is_named(self) -> None:
        tree = (person("I1", "Brás /Melro/", "M", "BIRT 1670"), person("I4", "Zita /Melro/", "F", "BIRT 1 MAY 1701"), family("F1", "I1", "", "I4"))
        text = self.match(line(), tree=tree)
        self.assertIn("@I4@ Zita Melro, child of @I1@ Brás Melro. The tree has no mother of @I4@ Zita Melro. The act names Rosa Papoila.", self.group(text, "Possible"))

    def test_another_mother_on_the_same_day_is_reported(self) -> None:
        tree = (person("I1", "Brás /Melro/", "M", "BIRT 1670"), person("I2", "Ana /Pisco/", "F"), person("I4", "Zita /Melro/", "F", "BIRT 1 MAY 1701"), family("F1", "I1", "I2", "I4"))
        text = self.match(line(), line(act="2", day="9 MAY 1705"), tree=tree)
        self.assertIn("The tree has other parents of @I4@ Zita Melro: @I1@ Brás Melro and @I2@ Ana Pisco. The act names Bras Melro and Rosa Papoila. Is it another couple with these names?", text)
        self.assertEqual(text.count("other parents"), 1)


class NoHintTests(MatchCase):
    def nobody(self, *lines: str, tree: tuple = TREE) -> str:
        text = self.match(*lines, tree=tree)
        self.assertNotIn("Probable", text)
        self.assertNotIn("Possible", text)
        found = self.group(text, "Nobody found: no couple of the tree fits, and no child with these parents.")
        self.assertTrue(found.splitlines()[0].endswith(f"({len(lines)}):"), found)
        return found

    def test_one_equal_name_is_no_hint(self) -> None:
        text = self.nobody(line(mother="Ana Pisco"), wedding("Rui Cotovia", "Ana Pisco", "9 JUN 1700", act="2"))
        self.assertIn("Only one name of the act fits: @I1@ Brás Melro.", text)
        self.assertIn("Only one name of the act fits: @I6@ Rui Cotovia.", text)

    def test_domingos_and_domingas_are_two_people(self) -> None:
        tree = (person("I1", "Domingas /Melro/", "F", "BIRT 1670"), person("I2", "Rosa /Papoila/", "F"), family("F1", "I1", "I2", wedding="1695"))
        self.nobody(line(father="Domingos Melro"), tree=tree)

    def test_a_witness_is_no_dead_wife_and_a_dead_wife_is_dead(self) -> None:
        self.nobody(wedding("Rui Cotovia", "Ana Pisco", "9 JUN 1700", remark="witness Ines Ventoinha"), wedding("Rui Cotovia", "Ana Pisco", "9 JUN 1702", act="2", remark="widower of Zita Dourado"))
        tree = tuple(one.replace("1 SEX F", "1 SEX F\n1 DEAT\n2 DATE 1711") if "Ventoinha" in one else one for one in TREE)
        self.nobody(wedding("Rui Cotovia", "Ana Pisco", "9 JUN 1700", remark="widower of Ines Ventoinha"), tree=tree)

    def test_the_years_must_be_possible(self) -> None:
        self.nobody(line(day="3 MAY 1801"), line(act="2", day="3 MAY 1671"), burial("Bras Melro", "1 MAY 1801", partner="Rosa Papoila", act="3"))

    def test_first_names_without_any_surname_are_no_hint(self) -> None:
        self.nobody(line(father="Bras", mother="Rosa"))

    def test_francisco_and_francisca_are_two_people(self) -> None:
        tree = (person("I1", "Francisca /Melro/", "F", "BIRT 1670"), person("I2", "Rosa /Papoila/", "F"), family("F1", "I1", "I2", wedding="1695"))
        self.nobody(line(father="Francisco Melro"), tree=tree)

    def test_an_unknown_name_fits_nobody(self) -> None:
        tree = (person("I1", "Unknown /Melro/", "M", "BIRT 1670"), person("I2", "Rosa /Papoila/", "F"), family("F1", "I1", "I2", wedding="1695"))
        self.nobody(line(father="Unknown Melro", mother="Ana Pisco"), tree=tree)


class PointTests(MatchCase):
    """What speaks for a hint and what against it."""

    CROWD = tuple(person(f"I{n}", f"{'Rosa' if n % 2 else 'Manuel'} /Silva/", "FM"[n % 2 == 0]) for n in range(100, 300))
    SILVA = (person("I1", "Manuel /Silva/", "M", "BIRT 1670"), person("I2", "Rosa /Silva/", "F"), family("F1", "I1", "I2", wedding="1695"))

    def hint(self, act: str, *others: str, tree: tuple = TREE) -> am.Hint:
        """The hint for the first of these acts."""
        found = am.match(am.Matcher(gedcom(*tree)), [ai.ActList(self.list_of(act, *others))])
        return next(one.hint for one in found if one.act.line == 11)

    def test_frequent_names_are_no_hint_and_rare_ones_are(self) -> None:
        act = {"person": "Ana", "father": "Manoel da Sylva", "mother": "Roza da Sylva"}
        self.assertEqual(self.hint(line(**act), tree=self.SILVA).level, am.PROBABLE)
        self.assertEqual(self.hint(line(**act), tree=(*self.SILVA, *self.CROWD)).level, am.NOBODY)
        self.assertEqual(self.hint(line(person="Ana"), tree=(*TREE, *self.CROWD)).level, am.PROBABLE)

    def test_a_name_of_many_acts_is_frequent_also_when_the_tree_has_it_once(self) -> None:
        act = line(person="Ana", father="Manoel da Sylva", mother="Roza da Sylva")
        others = [burial("Manoel da Sylva" if n % 2 else "Rosa da Silva", picture=str(n)) for n in range(20, 220)]
        self.assertEqual(self.hint(act, *others, tree=self.SILVA).level, am.NOBODY)

    def test_what_counts_against_a_couple(self) -> None:
        """Another surname, another by-name, other parents, an unusual age and another day: each takes points away."""
        tree = (person("I8", "Gil /Melro/", "M"), person("I9", "Eva /Pisco/", "F"), family("F8", "I8", "I9", "I1"), *TREE)
        good = self.hint(burial("Bras Melro", partner="Rosa Papoila", father="Gil Melro", mother="Eva Pisca"), tree=tree).score
        for worse in (
            {"person": "Bras Dourado"}, {"father": "Rui Melro"}, {"father": "Rui Melro", "mother": "Ana Dourada"}, {"day": "9 JUN 1768"}, {"partner": "Rosa Dourado"}, {"partner": "Ana Rosa Papoila"},
        ):
            with self.subTest(worse):
                act = {"person": "Bras Melro", "partner": "Rosa Papoila", "father": "Gil Melro", "mother": "Eva Pisca"} | worse
                self.assertLess(self.hint(burial(**act), tree=tree).score, good)
        trade = tuple(one.replace("Brás /Melro/", "Brás /Melro Carpinteiro/") for one in tree)
        same, other = (self.hint(burial("Bras Melro Moleiro", partner="Rosa Papoila"), tree=one).score for one in (tree, trade))
        self.assertLess(other + 0.5, same)
        unsure, sure = (self.hint(burial("Bras Melro", partner="Rosa Papoila", father=father), tree=tree).score for father in ("Rui[?] Melro", "Rui Melro"))
        self.assertLess(sure, unsure)

    def test_more_agrees_by_chance_in_a_large_tree(self) -> None:
        small, large = (self.hint(line(person="Ana"), tree=(*TREE, *(family(f"F{n}", "", "") for n in range(100, families)))).score for families in (600, 9000))
        self.assertLess(large + 0.8, small)

    def test_one_person_who_agrees_is_not_yet_the_couple(self) -> None:
        """The act names another wife with a frequent first name: the husband is known by his parents, but the wedding is another one."""
        tree = (person("I8", "Gil /Melro/", "M"), person("I9", "Eva /Pisco/", "F"), family("F8", "I8", "I9", "I1"), *TREE, *self.CROWD)
        text = self.hint(wedding("Bras Melro", "Rosa Dourado", father="Gil Melro", mother="Eva Pisca", day="11 NOV 1696"), tree=tree).text
        self.assertIn("The husband is @I1@ Brás Melro, child of @I8@ Gil Melro and @I9@ Eva Pisco (@F8@). The tree has another marriage, with @I2@ Rosa Papoila.", text)
        text = self.hint(wedding("Bras Melro", "Rosa Papoila", father="Gil Melro", mother="Eva Pisca", day="11 NOV 1695"), tree=tree).text
        self.assertIn("The wedding of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@). The tree has only 1695 for the wedding.", text)

    def test_a_first_name_that_nobody_could_read_is_not_another_name(self) -> None:
        tree = (*TREE, person("I8", "Gil /Lagarto/", "M"), family("F8", "I8", "", "I5"), *(person(f"I{n}", "Ana /Lagarto/", "F") for n in range(20, 28)))
        other, unread = (self.hint(wedding(groom, "Zita Melro", father="Gil", partner_father="Bras Melro", partner_mother="Rosa Papoila"), tree=tree) for groom in ("Rui Lagarto", "[..] Lagarto"))
        self.assertEqual((other.level, unread.level), (am.POSSIBLE, am.PROBABLE))
        self.assertIn("The wedding of @I4@ Zita Melro and @I5@ Tomé Lagarto (@F2@). The list has no first name of the husband. Look for it on the page.", unread.text)

    UNDATED = (
        person("I1", "Brás /Melro/", "M"), person("I2", "Rosa /Papoila/", "F"), person("I4", "Zita /Melro/", "F"), person("I5", "Tomé /Lagarto/", "M"),
        family("F1", "I1", "I2", "I4"), family("F2", "I5", "I4", wedding="11 NOV 1722"),
    )

    def test_the_wedding_of_another_child_tells_the_time_of_a_couple_without_dates(self) -> None:
        hints = [self.hint(wedding("Ivo Melro", "Luisa Pisco", day, father="Bras Melro", mother="Rosa Papoila"), tree=self.UNDATED) for day in ("9 JUN 1725", "9 JUN 1740", "9 JUN 1760", "9 JUN 1790")]
        self.assertEqual([hint.level for hint in hints], [am.PROBABLE, am.PROBABLE, am.POSSIBLE, am.NOBODY])
        self.assertEqual(sorted(hints, key=lambda hint: -hint.score), hints)
        self.assertGreater(hints[0].score, hints[1].score)
        for day, level in (("9 JUN 1700", am.PROBABLE), ("9 JUN 1740", am.POSSIBLE), ("9 JUN 1790", am.NOBODY), ("9 JUN 1625", am.NOBODY)):
            self.assertEqual(self.hint(line(person="Ana", day=day), tree=self.UNDATED).level, level, day)
        for day, level in (("9 JUN 1695", am.PROBABLE), ("9 JUN 1719", am.POSSIBLE), ("9 JUN 1725", am.NOBODY)):
            self.assertEqual(self.hint(wedding("Bras Melro", "Rosa Papoila", day), tree=self.UNDATED).level, level, day)

    def common_names(self, surname: str = "Silva") -> tuple:
        """Zita married on 11 November 1722. Her parents have names that many people in this tree have."""
        crowd = tuple(person(f"I{n}", f"{'Rosa' if n % 2 else 'Manuel'} /Silva/", "FM"[n % 2 == 0]) for n in range(100, 115))
        return (person("I1", f"Manuel /{surname}/", "M"), person("I2", "Rosa /Silva/", "F"), *self.UNDATED[2:], *crowd)

    def test_two_sisters_of_one_name_did_not_marry_on_one_day(self) -> None:
        act = {"partner_father": "Manoel da Sylva", "partner_mother": "Roza da Sylva"}
        zita, rita = (self.hint(wedding("Gil Pisco", f"{name} Silva", **act), tree=self.common_names()) for name in ("Zita", "Rita"))
        self.assertEqual((zita.level, rita.level), (am.POSSIBLE, am.PROBABLE))
        self.assertNotIn("On the same day", zita.text)

    def test_brothers_and_sisters_often_married_on_one_day(self) -> None:
        def hint(day: str, surname: str = "Silva") -> am.Hint:
            return self.hint(wedding("Ivo Silva", "Luisa Pisco", day, father="Manoel da Sylva", mother="Roza da Sylva"), tree=self.common_names(surname))

        same, other = hint("11 NOV 1722"), hint("9 JUN 1735")
        self.assertEqual((same.level, other.level), (am.PROBABLE, am.POSSIBLE))
        self.assertIn("The husband is a child, not in the tree yet, of @I1@ Manuel Silva and @I2@ Rosa Silva (@F1@). On the same day @I4@ Zita Melro married, another child of this couple.", same.text)
        self.assertNotIn("On the same day", other.text)
        self.assertEqual(hint("11 NOV 1722", surname="Dourado").level, am.NOBODY)

    def test_the_nearest_of_several_weddings_is_named_and_never_one_of_the_living(self) -> None:
        def hint(day: str, *more: str) -> am.Hint:
            tree = (*self.UNDATED[:2], person("I3", "Ivo /Melro/", "M", "DEAT 1770"), person("I4", "Zita /Cotovia/", "F", "DEAT 1770"), person("I5", "Brites /Gaio/", "F", "DEAT 1722"),
                    family("F1", "I1", "I2", "I3"), family("F2", "I3", "I4", wedding="11 NOV 1722"), family("F3", "I3", "I5", wedding="1 JUN 1722"), *more)
            return self.hint(wedding("Ivo Melro", "Luisa Ventoinha", day, father="Bras Melro", mother="Rosa Papoila"), tree=tree)

        self.assertIn("The wedding with @I4@ Zita Cotovia was 11 NOV 1722, and nobody", hint("20 NOV 1722").text)
        self.assertIn("The wedding with @I5@ Brites Gaio was 1 JUN 1722, and nobody", hint("9 JUN 1722").text)
        self.assertNotIn("so soon", hint("1722").text, "a year alone is no day")
        tree = (*self.UNDATED[:2], person("I3", "Ivo /Melro/", "M", "DEAT 1770"), person("I4", "Zita /Cotovia/", "F", "BIRT 1700", "RESI 1990"), family("F1", "I1", "I2", "I3"), family("F2", "I3", "I4", wedding="11 NOV 1722"))
        text = self.hint(wedding("Ivo Melro", "Luisa Ventoinha", "20 NOV 1722", father="Bras Melro", mother="Rosa Papoila"), tree=tree).text
        self.assertNotIn("11 NOV", text)
        self.assertNotIn("Zita", text)

    def test_the_same_day_with_another_bride_is_another_wedding(self) -> None:
        """A real error: a man of the tree and a namesake in the next parish, whose parents had the same first names, married on one day."""
        tree = (*self.UNDATED[:2], person("I3", "Ivo /Melro/", "M"), person("I4", "Zita /Cotovia/", "F"), family("F1", "I1", "I2", "I3"), family("F2", "I3", "I4", wedding="11 NOV 1722"))

        def hint(bride: str, surname: str = "Papoila") -> am.Hint:
            return self.hint(wedding("Ivo Pisco", bride, father="Bras Pisco", mother=f"Rosa {surname}"), tree=tree)

        other = hint("Luisa Ventoinha")
        self.assertNotIn("The husband is @I3@", other.text)
        self.assertNotIn("On the same day", other.text)
        self.assertEqual((other.level, hint("Zita Cotovia").level), (am.POSSIBLE, am.KNOWN))
        self.assertIn("The act of that very day calls the wife Luisa Ventoinha, and no part of this name agrees. Did a namesake marry on the same day, or is the name in the tree wrong?", other.text)
        self.assertIn("@I3@ Ivo Melro", hint("Zita Cotovia").text)
        self.assertIn("@I3@ Ivo Melro", hint("Zita Ventoinha").text)  # one name of the bride is enough

    def test_another_wedding_some_days_away_asks_too(self) -> None:
        """Nobody marries a second time within a year. So it is a namesake, or a date or a name is wrong."""
        def hint(day: str, *more: str, name: str = "Ivo") -> am.Hint:
            tree = (*self.UNDATED[:2], person("I3", "Ivo /Melro/", "M", "DEAT 1770"), person("I4", "Zita /Cotovia/", "F", "DEAT 1770"), family("F1", "I1", "I2", "I3", *(["I6"] if more else [])), family("F2", "I3", "I4", wedding="11 NOV 1722"), *more)
            return self.hint(wedding(f"{name} Melro", "Luisa Ventoinha", day, father="Bras Melro", mother="Rosa Papoila"), tree=tree)

        for day in ("10 NOV 1722", "12 NOV 1722", "9 JUN 1722", "16 DEC 1723"):
            self.assertEqual(hint(day).level, am.POSSIBLE, day)
            self.assertIn("The tree has another marriage, with @I4@ Zita Cotovia. The wedding with @I4@ Zita Cotovia was 11 NOV 1722, and nobody marries somebody else so soon. Is this a namesake, or is a date or a name wrong?", hint(day).text)
        for day in ("17 DEC 1723", "9 JUN 1730"):
            self.assertEqual(hint(day).level, am.PROBABLE, day)
            self.assertNotIn("so soon", hint(day).text)
        brother = person("I6", "Ivo /Melro/", "M", "DEAT 1780")
        self.assertEqual(hint("12 NOV 1722", brother).level, am.PROBABLE)
        self.assertIn("The husband is @I6@ Ivo Melro, child of", hint("12 NOV 1722", brother).text)  # the brother of the same name is free

    def test_common_names_and_a_shared_day_are_no_hint(self) -> None:
        """A real error, too: with names that half the parish has, the shared day alone made a "probable" of it."""
        names = (("Ivo /Melro/", "M"), ("Brás /Melro/", "M"), ("Rosa /Papoila/", "F"), ("Zita /Cotovia/", "F"), ("Ivo /Pisco/", "M"), ("Brás /Pisco/", "M"))
        tree = (*self.UNDATED[:2], person("I3", "Ivo /Melro/", "M"), person("I4", "Zita /Cotovia/", "F"), family("F1", "I1", "I2", "I3"), family("F2", "I3", "I4", wedding="11 NOV 1722"))
        for others in (3, 10):
            crowd = [person(f"X{n}{i}", name, sex) for i in range(others) for n, (name, sex) in enumerate(names)]
            self.assertEqual(self.hint(wedding("Ivo Pisco", "Luisa Ventoinha", father="Bras Pisco", mother="Rosa Papoila"), tree=(*tree, *crowd)).level, am.NOBODY, others)

    def test_another_bride_on_the_same_day_gives_no_source(self) -> None:
        """The list of dates without a source offered the act of the namesake. His own parents stand in the act, and hers are in the tree too."""
        tree = (*self.UNDATED[:2], person("I3", "Ivo /Melro/", "M"), person("I4", "Zita /Cotovia/", "F"), family("F1", "I1", "I2", "I3"), family("F2", "I3", "I4", wedding="11 NOV 1722"))

        def both(bride: str, *more: str, **parents: str) -> tuple[str, str]:
            text = self.match(wedding("Ivo Melro", bride, father="Bras Melro", mother="Rosa Papoila", **parents), tree=(*tree, *more))
            return text, self.group(text, "Dates of the tree that name no source")

        text, listed = both("Luisa Ventoinha")
        self.assertIn("@I3@ Ivo Melro and @I4@ Zita Cotovia (@F2@)", self.group(text, "Possible"))
        self.assertNotIn("not in the tree yet", text)
        self.assertEqual(listed, "")
        for bride in ("Zita Cotovia", "Luisa Cotovia", "Zita Ventoinha"):
            self.assertIn("wedding 11 NOV 1722", both(bride)[1], bride)
        hers = (person("I8", "Rui /Ventoinha/", "M"), person("I9", "Eva /Pisco/", "F"), family("F8", "I8", "I9", wedding="1695"))
        text = both("Luisa Ventoinha", *hers, partner_father="Rui Ventoinha", partner_mother="Eva Pisco")[0]
        self.assertIn("The wife is a child, not in the tree yet, of @I8@ Rui Ventoinha and @I9@ Eva Pisco (@F8@). Less sure: The wedding of @I3@", self.group(text, "Probable (1)"))

    def test_a_village_counts_in_every_spelling(self) -> None:
        for act, place in (("da Camarn.ra", "Camarneira, Covões"), ("nos Couoins", "Covões"), ("Auelans de Cima", "Avelãs de Cima"), ("da Quintam", "Quintã")):
            self.assertTrue(am._place_words(act) & am._place_words(place), act)

    def test_before_and_after_are_not_open_for_ever(self) -> None:
        for told, near, far in (("BIRT BEF 1700", "9 JUN 1720", "9 JUN 1580"), ("BIRT AFT 1700", "9 JUN 1730", "9 JUN 1890"), ("DEAT AFT 1640", "9 JUN 1660", "9 JUN 1850")):
            tree = (person("I1", "Brás /Melro/", "M", told), person("I2", "Rosa /Papoila/", "F"), family("F1", "I1", "I2"))
            for day, level in ((near, am.PROBABLE), (far, am.NOBODY)):
                self.assertEqual(self.hint(line(person="Ana", day=day), tree=tree).level, level, f"{told}, {day}")

    def test_the_very_day_counts_more_than_the_spelling_of_the_names(self) -> None:
        for bride in ("Ines Ventoinha", "Ines Dourado"):
            hint = self.hint(wedding("Rui Cotovia", bride, "9 JUN 1690"))
            self.assertIn(hint.level, (am.KNOWN, am.PROBABLE), bride)
        self.assertEqual(self.hint(wedding("Rui Cotovia", "Ines Dourado", "9 JUN 1699")).level, am.POSSIBLE)

    def test_a_wedding_with_quite_another_day_in_the_tree_is_never_probable(self) -> None:
        tree = (person("I8", "Gil /Cotovia/", "M", "BIRT 1620"), person("I9", "Eva /Pisco/", "F"), family("F8", "I8", "I9", "I6"), *TREE)
        near, far = (self.hint(wedding("Rui Cotovia", "Ines Ventoinha", day, father="Gil", mother="Eva"), tree=tree) for day in ("9 JUN 1691", "3 MAY 1699"))
        self.assertEqual((near.level, far.level), (am.PROBABLE, am.POSSIBLE))
        self.assertIn("The tree has 9 JUN 1690 for the wedding. Is it another couple with these names?", far.text)
        self.assertLess(far.score, near.score)

    def test_a_date_on_hold_rules_nobody_out(self) -> None:
        def tree(*born: str) -> tuple:
            return (person("I1", "Brás /Melro/", "M", *born), *TREE[1:-3], family("F1", "I1", "I2", wedding="1695"))
        self.assertEqual(self.hint(line(person="Ana"), tree=tree("BIRT 4 JAN 1700")).level, am.NOBODY)
        self.assertEqual(self.hint(line(person="Ana"), tree=tree("+1 BIRT", "+2 _DISPUTED_DATE 4 JAN 1700")).level, am.PROBABLE)

    def test_among_equal_couples_the_one_with_such_a_child_goes_first(self) -> None:
        more = (person("I8", "Brás /Melro/", "M", "BIRT 1668"), person("I9", "Rosa /Papoila/", "F"), person("I10", "Luísa /Melro/", "F"), family("F0", "I8", "I9", wedding="1694"), family("F9", "I8", "I9", "I10", wedding="1694"))
        self.assertIn("@I10@ Luísa Melro, child of @I8@ Brás Melro and @I9@ Rosa Papoila (@F9@).", self.hint(line(person="Luiza"), tree=(*TREE, *more)).text)

    def test_a_child_with_a_rare_name_says_more_than_one_with_a_frequent_name(self) -> None:
        crowd = (*self.CROWD, *(person(f"I{n}", "Ana /Dourado/", "F") for n in range(300, 400)))

        def score(name: str, *more: str, act: str = "") -> float:
            tree = (person("I1", "Brás /Melro/", "M"), person("I2", "Rosa /Papoila/", "F"), person("I4", f"{name} /Melro/", "F"), family("F1", "I1", "I2", "I4", wedding="1695"), *more, *crowd)
            return self.hint(act or wedding("Rui Pisco", name, partner_father="Bras Melro", partner_mother="Rosa Papoila"), tree=tree).score

        frequent, rare, married = score("Ana"), score("Zita"), score("Zita", person("I5", "Tomé /Lagarto/", "M"), family("F2", "I5", "I4"))
        self.assertAlmostEqual(frequent, married, delta=0.01)
        self.assertGreater(rare, frequent + 1)
        baptism = line(person="Zita")
        self.assertAlmostEqual(score("Zita", act=baptism), score("Zita", person("I5", "Tomé /Lagarto/", "M"), family("F2", "I5", "I4"), act=baptism), delta=0.01)


class DoubtTests(MatchCase):
    def test_two_couples_of_the_same_names_are_both_named(self) -> None:
        more = (person("I8", "Brás /Melro/", "M", "BIRT 1668"), person("I9", "Rosa /Papoila/", "F"), family("F8", "I8", "I9", wedding="1694"))
        text = self.match(line(person="Ana"), tree=(*TREE, *more))
        self.assertIn("These fit as well: @I8@ Brás Melro and @I9@ Rosa Papoila (@F8@).", self.group(text, "Possible"))
        self.assertNotIn("Probable", text)

    def test_a_couple_that_the_tree_holds_twice_is_no_second_couple(self) -> None:
        """One exact day in both shows it: of the wedding, of a birth, or of a child with the same name."""
        def copy(*child: str, wedding: str = "1695", born: str = "1670") -> tuple:
            return (person("I8", "Brás /Melro/", "M", f"BIRT {born}"), person("I9", "Rosa /Papoila/", "F"), *child, family("F8", "I8", "I9", *(["I10"] if child else []), wedding=wedding))

        first = (*TREE[:-3], family("F1", "I1", "I2", "I3", "I4", wedding="8 MAY 1695"), *TREE[-2:])
        for more in (copy(wedding="8 MAY 1695"), copy(born="4 JAN 1670"), copy(person("I10", "Ivo /Melro/", "M", "BAPM 2 FEB 1698"))):
            text = self.match(line(person="Ana"), tree=(*first, *more))
            self.assertIn("The tree may have this couple twice, also as @I8@ Brás Melro and @I9@ Rosa Papoila (@F8@).", self.group(text, "Probable (1)"))
            self.assertNotIn("fit as well", text)
        for more in (copy(wedding="9 MAY 1695"), copy(born="ABT 1670"), copy(person("I10", "Rui /Melro/", "M", "BIRT 2 FEB 1698"))):
            self.assertIn("These fit as well: @I8@ Brás Melro", self.group(self.match(line(person="Ana"), tree=(*first, *more)), "Possible"))
        self.assertIn("These fit as well", self.match(line(person="Ana"), tree=(*TREE, *copy())))
        two_wives = (person("I9", "Rosa /Papoila/", "F"), family("F8", "I1", "I9", wedding="1699"))
        self.assertIn("These fit as well: @I1@ Brás Melro and @I9@ Rosa Papoila (@F8@).", self.group(self.match(line(person="Ana"), tree=(*first, *two_wives)), "Possible"))

    def test_a_reading_that_is_not_sure_is_only_possible(self) -> None:
        text = self.match(line(sure="no", person="Eva"), line(act="2", person="Gil", mother="Rosa Pap[oila]"), line(act="3", person="Ana", remark="godmother Ines [..]"))
        self.assertIn("(2)", self.group(text, "Possible").splitlines()[0])
        self.assertIn("act 3: baptism of Ana", self.group(text, "Probable (1)"))

    def test_a_tree_without_dates_gives_only_possible_hints(self) -> None:
        tree = (person("I1", "Brás /Melro/", "M"), person("I2", "Rosa /Papoila/", "F"), person("I3", "Ivo /Melro/", "M", "DEAT 1 MAY 1790"), family("F1", "I1", "I2", "I3"))
        text = self.match(line(), tree=tree)
        self.assertIn("(1)", self.group(text, "Possible"))

    def test_a_name_alone_is_a_hint_only_for_a_burial_and_few_people(self) -> None:
        self.assertIn("Only the name and the years fit: @I6@ Rui Cotovia.", self.group(self.match(burial("Rui Cotovia", "1 MAY 1720")), "Possible"))
        many = tuple(person(f"I{n}", "Rui /Cotovia/", "M", "BIRT 1660") for n in range(20, 24))
        self.assertEqual(self.group(self.match(burial("Rui Cotovia", "1 MAY 1720"), tree=(*TREE, *many)), "Possible"), "")
        self.known(burial("Rui Cotovia", "1 MAY 1720"), tree=(*TREE, *many, person("I30", "Rui /Cotovia/", "M", "BIRT 1660", "BURI 1 MAY 1720")))

    def test_the_village_helps_when_a_burial_names_nobody_else(self) -> None:
        rui = person("I6", "Rui /Cotovia/", "M", "BIRT ABT 1660", "+1 RESI\n2 PLAC Moinho Velho, Portugal")
        tree = (*TREE[:5], rui, *TREE[6:-1], *(family(f"F{n}", "", "") for n in range(100, 9000)))
        self.assertIn("Only the name, the village and the years fit: @I6@ Rui Cotovia.", self.group(self.match(burial("Rui Cotovia", "1 MAY 1720", place="Moinho Velho"), tree=tree), "Possible"))
        self.assertEqual(self.group(self.match(burial("Rui Cotovia", "1 MAY 1720", place="Outra Banda"), tree=tree), "Possible"), "")

    def test_the_place_decides_between_very_common_names(self) -> None:
        """Forty people with one surname: the surname says little, and the village has to help."""
        crowd = tuple(person(f"I{n}", "Ivo /Silva/", "M", "BIRT 1700", f"+1 RESI\n2 PLAC Village {'ABCDEFGH'[n % 8] * 3}, Portugal") for n in range(20, 60))
        couple = (person("I1", "Bras /Silva/", "M", "BIRT 1670", "+1 RESI\n2 PLAC Moinho Velho, Portugal"), person("I2", "Rosa /Silva/", "F"), family("F1", "I1", "I2", wedding="1695"))
        act = {"person": "Ana", "father": "Bras Silva", "mother": "Rosa Silva"}
        text = self.match(line(**act, place="Moinho Velho"), line(act="2", **act, place="Portugal"), tree=(*couple, *crowd))
        self.assertIn("act 1", self.group(text, "Probable (1)"))
        self.assertIn("act 2", self.group(text, "Possible"))


class PrivacyTests(MatchCase):
    def test_acts_of_the_last_110_years_are_not_compared_and_not_named(self) -> None:
        tree = (*TREE, person("I8", "Quim /Lagarto/", "M", f"BIRT {THIS_YEAR - 90}"), person("I9", "Lena /Pisco/", "F"), family("F8", "I8", "I9", wedding=str(THIS_YEAR - 60)))
        text = self.match(line(person="Guida", father="Quim Lagarto", mother="Lena Pisco", day=str(THIS_YEAR - 55)), tree=tree)
        self.assertIn("Not compared, because people in acts of the last 110 years may be living: 1.", text)
        for name in ("Guida", "Quim", "Lena"):
            self.assertNotIn(name, text)

    def test_somebody_who_may_be_living_is_shown_by_id_only(self) -> None:
        """An old act can fit somebody without any date in the tree. The tree does not say that this person is dead."""
        tree = (person("I1", "Quim /Lagarto/", "M"), person("I2", "Lena /Pisco/", "F"), family("F1", "I1", "I2"))
        text = self.match(line(person="Ana", father="Joaquim Lagarto", mother="Lena Pisco"), line(act="2", person="Ana", father="Quim Lagarto", mother="Lena Pisco"), tree=tree)
        self.assertIn("@I1@ (possibly living) and @I2@ (possibly living) (@F1@)", text)


class EmptySearchTests(MatchCase):
    ROW = "| 2026-12-01 | CNT14/3/7 | 1700-1710, pictures 1-64 | full size | not found, for Rosa Papoila and Bras Melro | the parish next to it |"

    def rows(self, *rows: str, code: int, acts: tuple = (line(picture="41"),)) -> str:
        log = self.vault / "Negative_Searches.md"
        head = log.read_text(encoding="utf-8")
        log.write_text(head + "".join(row + "\n" for row in rows), encoding="utf-8")
        text = self.match(*acts, code=code)
        log.write_text(head, encoding="utf-8")
        return self.group(text, "Empty searches")

    def test_a_search_said_not_found_and_the_list_has_it(self) -> None:
        text = self.rows(self.ROW, code=1)
        self.assertIn("Empty searches that a list contradicts (1).", text)
        self.assertIn("not found, for Rosa Papoila and Bras Melro", text)
        self.assertIn("The list has it: picture 41, left, act 1: baptism of Zita", text)
        self.assertIn('write "corrected" and the picture into that row', text)

    def test_other_years_pictures_kinds_names_and_books_do_not_contradict(self) -> None:
        for old, new in (("1700-1710", "1710-1720"), ("1-64", "1-40"), ("full size", "full size, weddings"), ("Rosa Papoila", "Ana Pisco"), ("CNT14/3/7", "CNT14/3/8")):
            self.assertEqual(self.rows(self.ROW.replace(old, new), code=0), "", new)

    def test_a_row_that_was_corrected_stays_quiet(self) -> None:
        self.assertEqual(self.rows(self.ROW.replace("not found", "corrected, it is on picture 41; not found"), code=0), "")

    def test_what_a_search_does_not_rule_out_is_not_what_it_looked_for(self) -> None:
        self.assertNotEqual(self.rows(self.ROW.replace("the parish next to it", "a wedding on pictures 70-80, of Ana Pisco"), code=1), "")

    def test_the_words_of_an_older_row_are_understood(self) -> None:
        row = "Baptisms of CNT14/3/7, 1700 to 1710, images 3 to 118. Looked for: children of Brás Melro and Roza Papoyla. Nothing."
        self.assertIn("The list has it: picture 41", self.rows(row, code=1))

    def test_one_name_counts_for_the_person_of_the_act_and_for_a_rare_parent(self) -> None:
        row = self.ROW.replace("Rosa Papoila and Bras Melro", "Bras Melro")
        self.assertIn("picture 41", self.rows(row, code=1))
        often = tuple(line(picture="41", act=str(n), person=name) for n, name in enumerate(("Zita", "Ivo", "Ana", "Rui"), 1))
        self.assertEqual(self.rows(row, code=0, acts=often), "")
        self.assertIn("burial of Bras Melro", self.rows(row, code=1, acts=(*often, burial("Bras Melro", "9 MAY 1705", picture="42"))))

    def test_a_row_without_a_name_is_counted(self) -> None:
        self.rows(self.ROW.replace("not found, for Rosa Papoila and Bras Melro", "nothing"), code=0)
        with open(self.vault / "Negative_Searches.md", "a", encoding="utf-8") as log:
            log.write("| 2026-12-01 | CNT14/3/7 | 1700-1710 | full size | nothing | |\n")
        self.assertIn('1 empty search about these books could not be tested: write "for NAME" into the row.', self.match(line()))


class SourceTests(MatchCase):
    """A date of the tree without a source that stands on the very day of an act."""

    TITLE = "Dates of the tree that name no source"

    def test_a_date_without_a_source_gets_the_act_of_that_day(self) -> None:
        act = wedding("Ruy Cotouia", "Ines Ventoinha", "9 JUN 1690")
        part = self.group(self.match(act), self.TITLE)
        self.assertIn("@I6@ Rui Cotovia and @I7@ Inês Ventoinha (@F3@), wedding 9 JUN 1690", part)
        self.assertIn("picture", part)
        self.assertEqual(self.group(self.match(wedding("Ruy Cotouia", "Ines Ventoinha", "10 JUN 1690")), self.TITLE), "")

    def test_a_source_at_the_date_or_at_the_record_is_enough(self) -> None:
        act = wedding("Ruy Cotouia", "Ines Ventoinha", "9 JUN 1690")
        for line in ("2 SOUR @S1@", "1 SOUR @S1@"):
            couple = family("F3", "I6", "I7", wedding="9 JUN 1690") + f"\n{line}"
            self.assertEqual(self.group(self.match(act, tree=(*TREE[:-1], couple, "0 @S1@ SOUR\n1 TITL Weddings")), self.TITLE), "", line)

    def test_a_birthday_on_the_day_of_the_baptism(self) -> None:
        act = line(person="Ivo", father="Bras Melro", mother="Roza Papoila", day="2 FEB 1698")
        self.assertIn("@I3@ Ivo Melro, birth 2 FEB 1698. The act is a baptism, so the birth may be earlier", self.group(self.match(act), self.TITLE))

    def test_the_act_is_offered_only_for_the_one_whom_it_is_about(self) -> None:
        """A mother and her newborn child died on one day, and a husband and his wife. One burial says nothing about the other."""
        mother = (person("I1", "Brás /Melro/", "M", "BIRT 1670", "DEAT 5 MAY 1704"), person("I2", "Rosa /Papoila/", "F", "BIRT 1675", "DEAT 5 MAY 1704"),
                  person("I3", "Ana /Melro/", "F", "BIRT 4 MAY 1704", "DEAT 5 MAY 1704"), family("F1", "I1", "I2", "I3", wedding="1695"))
        child = self.group(self.match(burial("Ana", day="5 MAY 1704", father="Bras Melro", mother="Rosa Papoila"), tree=mother), self.TITLE)
        self.assertIn("@I3@ Ana Melro, death 5 MAY 1704. The act is a burial, so the death may be earlier", child)
        self.assertEqual([person for person in ("@I1@", "@I2@") if person in child.split(" / ")[0]], [])
        self.assertIn("(1)", child)
        husband = self.group(self.match(burial("Bras Melro", day="5 MAY 1704", partner="Rosa Papoila"), tree=mother), self.TITLE)
        self.assertIn("@I1@ Brás Melro, death 5 MAY 1704", husband)
        self.assertNotIn("@I2@ Rosa Papoila, death", husband)
        alone, namesake = person("I6", "Rui /Cotovia/", "M", "BIRT 1660", "DEAT 5 MAY 1704"), person("I7", "Rui /Cotovia/", "M", "BIRT 1665", "DEAT 5 MAY 1704")
        by_name = burial("Rui Cotovia", day="5 MAY 1704")
        self.assertIn("@I6@ Rui Cotovia, death 5 MAY 1704", self.group(self.match(by_name, tree=(*mother, alone)), self.TITLE))
        self.assertEqual(self.group(self.match(by_name, tree=(*mother, alone, namesake)), self.TITLE), "")  # nobody knows which of the two
        act = burial("Bras Melro", day="5 MAY 1704", partner="Rosa Papoila").replace("burial", "death", 1)
        self.assertNotIn("may be earlier", self.group(self.match(act, tree=mother), self.TITLE))

    def test_people_who_may_be_living_are_not_named(self) -> None:
        act = wedding("Rui Cotovia", "Ines Ventoinha", f"9 JUN {THIS_YEAR - 50}")
        tree = (person("I6", "Rui /Cotovia/", "M"), person("I7", "Inês /Ventoinha/", "F"), family("F3", "I6", "I7", wedding=f"9 JUN {THIS_YEAR - 50}"))
        self.assertEqual(self.group(self.match(act, tree=tree), self.TITLE), "")


class CommandTests(MatchCase):
    def test_nothing_is_changed(self) -> None:
        self.match(line())
        before = {path: path.read_bytes() for path in self.vault.rglob("*") if path.is_file()}
        self.acts("match", "--gedcom", str(self.tree))
        self.assertEqual({path: path.read_bytes() for path in self.vault.rglob("*") if path.is_file()}, before)

    def test_one_book_or_another_folder(self) -> None:
        self.match(line())
        self.list_of(line(person="Ana"), book="CNT14/9/1")
        self.assertIn("Compared 2 acts of 2 lists (page_index/CNT14_3_7.tsv, page_index/CNT14_9_1.tsv)", self.acts("match", "--gedcom", str(self.tree))[1])
        self.assertIn("Compared 1 act of 1 list (page_index/CNT14_9_1.tsv)", self.acts("match", "CNT14/9/1", "--gedcom", str(self.tree))[1])
        elsewhere = self.vault.parent / "lists"
        shutil.copytree(self.vault / "page_index", elsewhere)
        self.assertIn("Compared 2 acts of 2 lists (lists/CNT14_3_7.tsv", self.acts("match", "--gedcom", str(self.tree), "--index", str(elsewhere))[1])
        tree, self.vault = self.tree, self.vault.parent / "no_vault"
        text = self.acts("match", "--gedcom", str(tree), "--index", str(elsewhere))[1]
        self.assertIn("The list of empty searches was not tested, because there is no vault here.", text)
        self.assertNotIn("archivist before read", text)

    def test_missing_files_are_named(self) -> None:
        code, text = self.acts("match", "--gedcom", str(self.vault / "tree.ged"))
        self.assertEqual(code, 2)
        self.assertIn("There is no list of acts", text)
        self.list_of(line())
        code, text = self.acts("match", "--gedcom", str(self.vault / "tree.ged"))
        self.assertEqual(code, 2)
        self.assertIn("tree.ged", text)
        (self.vault / "tree.ged").write_text("{}", encoding="utf-8")
        code, text = self.acts("match", "--gedcom", str(self.vault / "tree.ged"))
        self.assertEqual(code, 2)
        self.assertIn("tree.ged holds no people. Is it the family tree, a GEDCOM file?", text)
        (self.vault / "tree.ged").write_bytes(gedcom(*TREE))
        code, text = self.acts("match", "--gedcom", str(self.vault / "tree.ged"), "--index", str(self.vault / "nowhere"))
        self.assertEqual(code, 2)
        self.assertIn("The folder must hold files such as CNT14_3_7.tsv", text)

    def test_wrong_lines_of_the_list_are_mentioned(self) -> None:
        self.assertIn("Something is wrong in 1 line of the lists, so these acts may be missed: archivist acts check", self.match(line(), line(act="2", day="31 FEB 1700", person="Ivo")))

    def test_a_long_group_is_cut_and_says_so(self) -> None:
        acts = tuple(line(picture=str(n), person="Ana", father="Luis Dourado", mother="Ana Pisco") for n in range(1, 26))
        self.assertIn("... and 5 more. Add --limit 0 to see all.", self.match(*acts))
        self.assertNotIn("more. Add", self.match(*acts, options=("--limit", "0")))

    def test_the_sample_vault_shows_a_hint_and_a_wrong_empty_search(self) -> None:
        iv.initialize_vault(self.vault.parent / "demo", demo=True)
        self.vault = self.vault.parent / "demo"
        code, text = self.acts("match", "--gedcom", str(self.vault / "sample_tree.ged"))
        self.assertEqual(code, 1, text)
        self.assertIn("The list has it: picture 41", text)
        self.assertIn("The tree has no parents of @I1@ Manuel Silva. The act names Antonio da Sylva and Josefa Papoila.", self.group(text, "Probable (1)"))
        self.assertEqual(self.acts("check")[0], 0)


if __name__ == "__main__":
    unittest.main()
