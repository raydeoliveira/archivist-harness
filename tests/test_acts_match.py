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
        text = self.match(wedding("Rui Lagarto", "Zita Melro", partner_father="Bras Melro", partner_mother="Rosa Papoila"))
        self.assertIn("The wife is @I4@ Zita Melro, child of @I1@ Brás Melro and @I2@ Rosa Papoila (@F1@). The tree has another marriage, with @I5@ Tomé Lagarto.", text)

    def test_a_later_wedding_is_known_by_the_dead_wife_or_husband(self) -> None:
        text = self.match(
            wedding("Rui Cotovia", "Ana Pisco", "9 JUN 1700", remark="widower of Ignes Ventoinha"),
            wedding("Ivo Dourado", "Rosa Papoila", "9 JUN 1715", act="2", partner_father="Tome Papoila", partner_mother="Ana Lagarto", remark="she is the widow of Braz Melro"),
        )
        found = self.group(text, "Probable (2)")
        self.assertIn("A later wedding: the remark says \"widower of Ignes Ventoinha\", and the tree has the couple @I6@ Rui Cotovia and @I7@ Inês Ventoinha (@F3@). The tree has no other marriage of this person.", found)
        self.assertIn("the tree has the couple @I2@ Rosa Papoila and @I1@ Brás Melro (@F1@). The tree has no other marriage of this person. The tree has no parents of @I2@ Rosa Papoila. The act names Tome Papoila and Ana Lagarto.", found)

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
        return self.group(text, f"Not in the tree: no couple and no child with these parents ({len(lines)})")

    def test_one_equal_name_is_no_hint(self) -> None:
        text = self.nobody(line(mother="Ana Pisco"), wedding("Rui Cotovia", "Ana Pisco", "9 JUN 1700", act="2"))
        self.assertIn("Only one name of the act fits: @I1@ Brás Melro.", text)
        self.assertIn("Only one name of the act fits: @I6@ Rui Cotovia.", text)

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


class DoubtTests(MatchCase):
    def test_two_couples_of_the_same_names_are_both_named(self) -> None:
        more = (person("I8", "Brás /Melro/", "M", "BIRT 1668"), person("I9", "Rosa /Papoila/", "F"), family("F8", "I8", "I9", wedding="1694"))
        text = self.match(line(person="Ana"), tree=(*TREE, *more))
        self.assertIn("These fit as well: @I8@ Brás Melro and @I9@ Rosa Papoila (@F8@).", self.group(text, "Possible"))
        self.assertNotIn("Probable", text)

    def test_a_reading_that_is_not_sure_is_only_possible(self) -> None:
        text = self.match(line(sure="no"), line(act="2", mother="Rosa Pap[oila]"), line(act="3", person="Ana", remark="godmother Ines [..]"))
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
