"""Tests for undo files and for the checks before a tree replaces another or goes public. All families are invented."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import gzip
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import gedcom_history as gh  # noqa: E402
import gedcom_model as gm  # noqa: E402
import tree_check as tc  # noqa: E402
from test_preflight import whole  # noqa: E402
from test_tree_check import COUPLE, family, gedcom, person, source  # noqa: E402

THIS_YEAR = date.today().year


def village(count: int) -> bytes:
    return gedcom(*(person(f"I{n}", f"Anselmo{'abcdefghij'[n % 10]} /Ventoinha/", "M", f"BIRT {1 + n % 28} MAR {1700 + n % 90}", "+1 DEAT Y") for n in range(count)))


class TreeCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def file(self, name: str, content: bytes) -> str:
        path = self.dir / name
        path.write_bytes(content)
        return str(path)

    def run_tool(self, *argv: str) -> tuple[int, dict | str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = gh.main(list(argv))
        text = out.getvalue()
        return code, json.loads(text) if text.startswith("{") else text


class ReplaceTests(TreeCase):
    def replace(self, before: bytes, after: bytes, *more: str) -> tuple[int, dict | str]:
        return self.run_tool("stage-b-preflight", "--before", self.file("old.ged", before), "--after", self.file("new.ged", after), *more)

    def test_an_empty_or_cut_tree_is_refused(self) -> None:
        old = village(50)
        for name, new in (("empty", gedcom()), ("no bytes", b""), ("cut in the middle", old[:len(old) // 2]), ("6 of 50 people", village(6))):
            with self.subTest(name):
                code, result = self.replace(old, new)
                self.assertEqual(code, 2)
                self.assertFalse(result["pass"])
        self.assertIn("44 people and 0 families of the old version are missing", result["reason"])
        self.assertIn("--allow-removed 44", result["reason"])

    def test_a_wrong_link_of_the_new_version_does_not_name_a_living_person(self) -> None:
        """Ana stands in an old family by mistake, and then the new version alone would take her for dead."""
        def tree(*wife: str) -> bytes:
            return whole(
                person("N", "Nuno /Ventoinha/", "M", "BIRT 1940", "DEAT 2011"), person("A", "Ana /Ventoinha/", "F"), family("F", "N", "", "A", wedding="4 JUN 1965"),
                person("T", "Tomé /Pisco/", "M", "BIRT 1715", "DEAT 1785"), person("R", "Rosa /Pisco/", "F", "BIRT 1745", "DEAT 1805"), family("G", "T", *(wife or ("",)), "R", wedding="1742"),
                person("Z", "Zita /Papoila/", "F", "BIRT 1700"), family("H", "", "Z", *(["A"] if wife else [])))
        _, result = self.replace(tree(), tree("A"))
        self.assertIn("@A@ (possibly living)", json.dumps(result))
        self.assertNotIn("Ana", json.dumps(result))

    def test_a_death_in_the_new_version_takes_the_cover_away(self) -> None:
        """Ana may be living in the old version. The new one says when she died, so a message about her can name her."""
        rui = person("R", "Rui /Ventoinha/", "M", "BIRT 1953", "DEAT 1990")
        before = whole(person("A", "Ana /Ventoinha/", "F", "BIRT 1950"), rui)
        for death, named in ((("DEAT 3 MAY 1989",), True), ((), False)):
            result = self.replace(before, whole(person("A", "Ana /Ventoinha/", "F", "BIRT 1950", *death), rui, family("F", "", "A", "R")))[1]
            self.assertIn("@A@", result["changes"]["new_probable_errors"][0])
            self.assertEqual("Ana Ventoinha" in json.dumps(result), named)
        self.assertEqual(self.replace(before, whole(rui), "--allow-removed", "1")[0], 0, "somebody living can be taken out")

    def test_a_removal_on_purpose_needs_the_number(self) -> None:
        self.assertEqual(self.replace(village(50), village(48), "--allow-removed", "1")[0], 2)
        code, result = self.replace(village(50), village(48), "--allow-removed", "2", "--patch-out", str(self.dir / "undo.gz"))
        self.assertEqual((code, result["changes"]["people"]), (0, [50, 48]))
        self.assertTrue((self.dir / "undo.gz").exists())

    def test_only_new_probable_errors_block(self) -> None:
        mother = person("W", "Rosa /Papoila/", "F", "BIRT 1 MAY 1750", "+1 DEAT Y")
        child = person("C", "Joana /Papoila/", "F", "BIRT 1 MAY 1700", "+1 DEAT Y")
        wrong, right = whole(mother, child, family("F", "", "W", "C")), whole(mother, child)
        self.assertEqual(self.replace(wrong, wrong)[0], 0)
        code, result = self.replace(right, wrong)
        self.assertEqual(code, 2)
        self.assertIn("1 new probable error.", result["reason"])

    def test_a_new_relative_in_an_old_contradiction_blocks(self) -> None:
        """Ana was born in 1847, and her grandson Ivo in 1868. A change that gives Ivo a brother of 1870 adds to the mistake. Taking one of them out adds nothing."""
        def tree(ivo: str, *brothers: str, tag: str = "BIRT") -> bytes:
            children = [person(f"C{n}", f"{name} /Melro/", "M", f"BIRT {year}", "DEAT 1890") for n, (name, year) in enumerate(zip(("Ivo", "Rui", "Tomé"), (ivo, *brothers))) if year]
            return whole(person("A", "Ana /Melro/", "F", f"{tag} 1847", "DEAT 1900"), person("B", "Gil /Melro/", "M", "DEAT 1899"), *children,
                         family("F", "", "A", "B"), family("G", "B", "", *(f"C{n}" for n, year in enumerate((ivo, *brothers)) if year)))

        for before, after, fine in (
            (("1868",), ("1868", "1870"), False), (("1868",), ("1868", "1890"), True), (("1868", "1870"), ("1868", "1872"), False),
            (("1868", "1870"), ("1868",), True), (("1868", "1870"), ("", "1870"), True), (("1868",), ("1869",), False),
        ):
            with self.subTest(before=before, after=after):
                code, result = self.replace(tree(*before), tree(*after), "--allow-removed", "1")
                self.assertEqual(code, 0 if fine else 2)
                if not fine:
                    self.assertIn("1 new probable error.", result["reason"])
        for before, after, number in ((("1868",), ("1868", "1870"), 1), (("1868", "1870"), ("1868",), 0), (("1868",), ("1869",), 0)):
            with self.subTest("baptized, so the finding only asks", before=before, after=after):
                warnings = self.replace(tree(*before, tag="BAPM"), tree(*after, tag="BAPM"), "--allow-removed", "1")[1]["changes"]["new_warnings"]
                self.assertEqual(len([text for text in warnings if text.startswith("undated-between")]), number)

    def test_an_old_finding_that_only_weighs_more_is_not_new(self) -> None:
        """One more child with birth and baptism on one day can make all the others suspicious. Nothing about them has changed."""
        def tree(same: int) -> bytes:
            return whole(*(person(f"T{n}", f"Tecla /Melro {n}/", "F", f"BIRT {n} JUN 1730", f"BAPM {n + 7 * (n > same)} JUN 1730", "DEAT 1790") for n in range(1, 21)))

        old, new = tree(4), tree(5)
        levels = [{f["level"] for f in tc.check_tree(raw, only=["birth-is-baptism"])["findings"]} for raw in (old, new)]
        self.assertEqual(levels, [{"advice"}, {"review"}])
        warnings = self.replace(old, new)[1]["changes"]["new_warnings"]
        self.assertEqual(len(warnings), 1)
        self.assertIn("@T5@ Tecla Melro 5", warnings[0])

    def test_only_new_faults_in_single_lines_block(self) -> None:
        """An old link that leads nowhere is no reason to refuse every correction."""
        fine, faulty = whole(person("A", "Anselmo /Ventoinha/", "M", "BIRT 1700")), whole(person("A", "Anselmo /Ventoinha/", "M", "BIRT 1700", "+2 SOUR @S9@"))
        self.assertEqual(self.replace(faulty, faulty.replace(b"1700", b"1701"))[0], 0)
        self.assertEqual(self.replace(faulty, fine)[0], 0)
        code, result = self.replace(fine, faulty)
        self.assertEqual(code, 2)
        self.assertEqual(result["reason"], "The new version brings 1 new fault. First: No such record in the file: @A@ BIRT SOUR @S9@. Add the record, or take the link out.")

    def test_the_public_check_is_possible_in_the_same_step(self) -> None:
        old, new = village(3), gedcom(*village(3).decode().splitlines()[2:-1], person("L", "Zulmira /Papoila/", "F", f"BIRT 1 MAY {THIS_YEAR - 30}"))
        self.assertEqual(self.replace(old, new)[0], 0)
        code, result = self.replace(old, new, "--public-check")
        self.assertEqual(code, 2)
        self.assertIn("privacy", result["reason"])


class LostSourceTests(unittest.TestCase):
    """A fact, a person or a couple that named a source in the old version and names none in the new one."""

    ACT = source("S1", "Baptisms of Vila Nova, 1690-1710")
    CITED = ("+2 SOUR @S1@",)
    BIRTH = "birth 3 MAY 1700 of @B@ Rosa Papoila"

    @staticmethod
    def rosa(*lines: str, birth: str = "BIRT 3 MAY 1700", xref: str = "B", name: str = "Rosa /Papoila/") -> str:
        return person(xref, name, "F", birth, *lines)

    def lost(self, old: tuple[str, ...], new: tuple[str, ...]) -> list[str]:
        return gh.facts_without_their_source(gm.parse_tree(gedcom(*old)), gm.parse_tree(gedcom(*new)))

    def test_the_source_of_a_fact_is_gone(self) -> None:
        old = self.rosa(*self.CITED), self.ACT
        for name, new in (
            ("the line", (self.rosa(), self.ACT)), ("the source record", (self.rosa(*self.CITED),)), ("everything in the source record", (self.rosa(*self.CITED), "0 @S1@ SOUR\n1 TITL\n1 CHAN\n2 DATE 1 JAN 2020")),
            ("only a page is left", (self.rosa("+2 SOUR", "+3 PAGE f. 80"), self.ACT)), ("somebody was added", (self.rosa(), person("I7", "Ivo /Melro/", "M"), self.ACT)),
        ):
            with self.subTest(name):
                self.assertEqual(self.lost(old, new), [self.BIRTH])
        self.assertEqual(self.lost(old, (self.rosa(xref="I7"), self.ACT)), ["birth 3 MAY 1700 of @I7@ Rosa Papoila"])

    def test_the_same_fact_in_another_spelling(self) -> None:
        old = self.rosa(*self.CITED, birth="CHR 3 MAY 1700"), self.ACT
        self.assertEqual(self.lost(old, (self.rosa(birth="BAPM 03 May 1700"), self.ACT)), ["baptism 03 May 1700 of @B@ Rosa Papoila"])
        self.assertEqual(self.lost(old, (self.rosa(*self.CITED, "BAPM 3 MAY 1700", birth="CHR 3 MAY 1700"), self.ACT)), [])  # one of the two lines names it

    def test_nothing_is_lost(self) -> None:
        old = self.rosa(*self.CITED), self.ACT
        for name, new in (
            ("the same", old), ("a cleaned title", (self.rosa(*self.CITED), source("S1", "Baptisms"))), ("another source", (self.rosa("+2 SOUR @S2@"), source("S2", "Baptisms"))),
            ("the source in words", (self.rosa("+2 SOUR Baptisms of Vila Nova"),)), ("the person was taken out", (person("A", "Ivo /Melro/", "M"),)), ("no fact, no source", (person("B", "Rosa /Papoila/", "F", "+1 SOUR @S1@"), self.ACT)),
        ):
            with self.subTest(name):
                self.assertEqual(self.lost(old, new), [])
        self.assertEqual(self.lost((self.rosa(),), (self.rosa(),)), [])  # there never was one

    def test_people_of_one_name_and_one_date(self) -> None:
        first, second = self.rosa(*self.CITED), self.rosa(*self.CITED, xref="C")
        self.assertEqual(self.lost((first, second, self.ACT), (first, self.rosa(xref="C"), self.ACT)), ["birth 3 MAY 1700 of @C@ Rosa Papoila"])
        self.assertEqual(self.lost((first, self.rosa(xref="C"), self.ACT), (first, self.rosa(xref="C"), self.ACT)), [])
        self.assertEqual(self.lost((first, second, self.ACT), (first, self.ACT)), [])
        third = self.rosa(xref="D")  # never had a source, and one of the others still has it
        self.assertEqual(self.lost((first, second, third, self.ACT), (first, third, self.ACT)), [])

    def test_two_cards_were_joined_and_the_source_stood_on_the_other_one(self) -> None:
        old = self.rosa(*self.CITED), self.rosa(xref="C"), self.ACT
        self.assertEqual(self.lost(old, (self.rosa(xref="C"), self.ACT)), ["birth 3 MAY 1700 of @C@ Rosa Papoila"])
        self.assertEqual(self.lost(old, (self.rosa(*self.CITED, xref="C"), self.ACT)), [])
        self.assertEqual(self.lost((*old, self.rosa(xref="D")), (self.rosa(*self.CITED, xref="C"), self.rosa(xref="D"), self.ACT)), [])
        moved = self.rosa(*self.CITED, birth="BIRT 4 MAY 1700"), self.rosa(xref="C"), self.ACT  # nobody was joined: @B@ got another date
        self.assertEqual(self.lost(old, moved), [])

        def couples(day: str) -> tuple[str, ...]:
            people = [person(xref, name, sex, "DEAT 1770") for xref, name, sex in (("H", "Tomé /Cotovia/", "M"), ("W", "Rosa /Papoila/", "F"), ("I", "Tomé /Cotovia/", "M"), ("X", "Rosa /Papoila/", "F"))]
            return *people, family("F", "H", "W", wedding=day, extra=("2 SOUR @S1@",)), family("G", "I", "X", wedding="4 MAY 1725"), self.ACT
        self.assertEqual(self.lost(couples("4 MAY 1725"), couples("9 JUN 1731")), [])

    def test_a_person_or_a_couple_without_any_source(self) -> None:
        """Many trees cite a source for the whole person, and not below one fact."""
        old, whole_person = (self.rosa("+1 SOUR @S1@"), self.ACT), ["person @B@ Rosa Papoila"]
        self.assertEqual(self.lost(old, (self.rosa(), self.ACT)), whole_person)
        self.assertEqual(self.lost(old, (self.rosa(birth="BIRT 4 MAY 1700"), self.ACT)), whole_person)
        self.assertEqual(self.lost(old, (self.rosa(name="Rosa /Papoila Melro/"), self.ACT)), ["person @B@ Rosa Papoila Melro"])
        self.assertEqual(self.lost(old, (self.rosa(xref="I7"), self.ACT)), ["person @I7@ Rosa Papoila"])
        self.assertEqual(self.lost(old, (self.rosa(*self.CITED), self.ACT)), [])  # moved to the birth
        two = self.rosa("+1 SOUR @S1@", "+1 SOUR @S2@"), self.ACT, source("S2", "Burials")
        self.assertEqual(self.lost(two, old), [])
        self.assertEqual(self.lost((self.rosa(*self.CITED, "+1 SOUR @S1@"), self.ACT), (self.rosa(), self.ACT)), [self.BIRTH])  # said once

        def couple(*lines: str) -> tuple[str, ...]:
            return *COUPLE, "\n".join(("0 @F@ FAM", "1 HUSB @H@", "1 WIFE @W@", *lines)), self.ACT
        self.assertEqual(self.lost(couple("1 MARR", "2 SOUR @S1@"), couple("1 MARR Y")), ["couple @H@ Anselmo Ventoinha and @W@ Quitéria Papoila"])
        self.assertEqual(
            self.lost(couple("1 MARR", "2 DATE 4 MAY 1725", "2 SOUR @S1@"), couple("1 MARR", "2 DATE 4 MAY 1725")), ["wedding 4 MAY 1725 of @H@ Anselmo Ventoinha and @W@ Quitéria Papoila"])
        other_wife = *couple("1 MARR")[:2], person("Z", "Zita /Cotovia/", "F", "DEAT 1770"), "0 @F@ FAM\n1 HUSB @H@\n1 WIFE @Z@\n1 MARR Y", self.ACT
        self.assertEqual(self.lost(couple("1 MARR", "2 SOUR @S1@"), other_wife), ["couple @H@ Anselmo Ventoinha and @Z@ Zita Cotovia"])

    def test_a_copy_with_other_numbers(self) -> None:
        """@A@ is somebody else in the copy. Only names and dates tell who is who."""
        def tree(a: str, b: str, *cited: str) -> tuple[str, ...]:
            rosa, ivo = person(a, "Rosa /Papoila/", "F", "BIRT 1700", "+1 SOUR @S1@"), person(b, "Ivo /Melro/", "M", "BIRT 1698", *cited)
            return rosa, ivo, self.ACT
        self.assertEqual(self.lost(tree("A", "B"), tree("B", "A")), [])
        self.assertEqual(self.lost(tree("A", "B", "+1 SOUR @S1@"), tree("B", "A")), ["person @A@ Ivo Melro"])
        # Of two people with one name only the one without a source came into the copy.
        self.assertEqual(self.lost((self.rosa("+1 SOUR @S1@"), self.rosa(birth="BIRT 1730", xref="C"), self.ACT), (self.rosa(birth="BIRT 1730", xref="I7"), self.ACT)), [])

        def child(xref: str, father: str, *cited: str) -> tuple[str, ...]:
            return person(xref, "Rosa /Papoila/", "F", *cited), person(f"P{xref}", father, "M", "DEAT 1770"), family(f"F{xref}", f"P{xref}", "", xref)
        self.assertEqual(self.lost((*child("B", "Tomé /Papoila/", "+1 SOUR @S1@"), *child("C", "Rui /Papoila/"), self.ACT), (*child("I7", "Rui /Papoila/"), self.ACT)), [])

    def test_nobody_who_may_be_living_is_named(self) -> None:
        def zulmira(*lines: str, xref: str = "B", death: tuple[str, ...] = ()) -> str:
            return self.rosa(*lines, *death, birth="BIRT 3 MAY 1971", xref=xref, name="Zulmira /Cotovia/")
        old = zulmira(*self.CITED), self.ACT
        self.assertEqual(self.lost(old, (zulmira(), self.ACT)), ["birth (date hidden) of @B@ (possibly living)"])
        self.assertEqual(self.lost((zulmira("+1 SOUR @S1@"), self.ACT), (zulmira(), self.ACT)), ["person @B@ (possibly living)"])
        self.assertEqual(self.lost((zulmira(*self.CITED, death=("DEAT 1980",)), self.ACT), (zulmira(), self.ACT)), ["birth (date hidden) of @B@ (possibly living)"])
        for new in (zulmira(death=("DEAT 1980",)), zulmira(xref="I7", death=("DEAT 1980",))):  # only the old tree knows it
            self.assertEqual(len(shown := self.lost(old, (new, self.ACT))), 1)
            self.assertNotIn("Zulmira", shown[0])
            self.assertNotIn("1971", shown[0])

    def test_the_numbers_by_kind(self) -> None:
        texts = ["death 1760 of @A@ Ivo Melro", "birth 1700 of @A@ Ivo Melro", "death 1761 of @B@ Rosa Papoila", "person @C@ Rui Melro", "person @D@ Gil Melro"]
        self.assertEqual(gh.by_kind(texts), "2 deaths, 2 people, 1 birth")


class AuditTests(TreeCase):
    def audit(self, content: bytes, *more: str) -> tuple[int, dict]:
        return self.run_tool("audit-gedcom", self.file("tree.ged", content), *more)

    def test_who_may_be_living(self) -> None:
        may_live = {
            "no date at all": (), "baptism only": (f"BAPM 3 MAY {THIS_YEAR - 36}",), "no death": (f"BIRT {THIS_YEAR - 100}",),
            "only a tick": (f"BIRT {THIS_YEAR - 100}", "+1 DEAT Y"),
        }
        dead = {
            "dated death": (f"BIRT {THIS_YEAR - 96}", f"DEAT 4 JUN {THIS_YEAR - 20}"), "old": ("BIRT 1790",),
            "death with a source": (f"BIRT {THIS_YEAR - 96}", "+1 DEAT Y", "+2 SOUR Deaths, book 3, f. 4"),
        }
        for name, facts in (may_live | dead).items():
            with self.subTest(name):
                code, result = self.audit(gedcom(person("I1", "Zulmira /Papoila/", "F", *facts)), "--public-check")
                self.assertEqual(code, 2 if name in may_live else 0, result["privacy_hits"])
                self.assertNotIn("Zulmira", json.dumps(result))

    def test_an_earlier_cut_off_year_and_open_dates(self) -> None:
        """A date such as "after 1700" has no last day. That must not stop the whole check."""
        old = THIS_YEAR - 120
        tree = whole(
            person("A", "Zulmira /Papoila/", "F", f"BIRT {old}"), person("H", "Tomé /Ventoinha/", "M", "BIRT AFT 1700"), person("C", "Rui /Ventoinha/", "M", "BIRT 1725"),
            person("X", "Ivo /Melro/", "M", "BIRT AFT 1700", "DEAT 1790"), person("Y", "Eva /Melro/", "F", "+1 DEAT Y"), family("F", "H", "", "C"),
        )
        self.assertEqual(self.audit(tree, "--public-check")[1]["privacy_hits"], [])
        code, result = self.audit(tree, "--public-check", "--living-cutoff", str(old))
        self.assertEqual(code, 2)
        self.assertIn("1 person may be living", result["privacy_hits"][0])
        self.assertIn("@A@", result["privacy_hits"][0])
        for born, code in ((f"1 JAN {old}", 2), (f"31 DEC {old - 1}", 0)):
            with self.subTest(born):
                self.assertEqual(self.audit(whole(person("A", "Zulmira /Papoila/", "F", f"BIRT {born}")), "--public-check", "--living-cutoff", str(old))[0], code)

    def test_addresses_and_telephone_numbers(self) -> None:
        for text in ("+351 912 345 678", "00351 912 345 678", "(555) 123-4567", "ana@example.org", "/Users/ana/tree.ged"):
            with self.subTest(text):
                content = gedcom(person("I1", "Anselmo /Ventoinha/", "M", "BIRT 1700", f"+1 NOTE ask {text} for more"))
                self.assertEqual(self.audit(content)[0], 0)
                self.assertEqual(self.audit(content, "--public-check")[0], 2)

    def test_fields_that_are_private_whatever_they_hold(self) -> None:
        for line, kind in (
            ("1 RESN confidential", "marked as private"), ("1 _PRIV Y", "marked as private"), ("1 SSN 000-00-0000", "identity number"),
            ("1 NOTE shares 45 cM with a cousin", "DNA data"),
        ):
            with self.subTest(line):
                content = gedcom(person("I1", "Anselmo /Ventoinha/", "M", "BIRT 1700", "+" + line))
                self.assertEqual(self.audit(content)[0], 0)
                code, result = self.audit(content, "--public-check")
                self.assertEqual(code, 2)
                self.assertIn(kind.lower(), result["privacy_hits"][0].lower())
                self.assertNotIn("000-00", json.dumps(result))
        for line in ("1 RESN locked", "1 _PRIV N"):
            self.assertEqual(self.audit(gedcom(person("I1", "Anselmo /Ventoinha/", "M", "BIRT 1700", "+" + line)), "--public-check")[0], 0)

    def test_a_missing_private_list_is_an_error(self) -> None:
        code, text = self.audit(village(2), "--public-check", "--shield-config", str(self.dir / "none.json"))
        self.assertEqual(code, 2)
        self.assertIn("nobody searched for the private names", text)

    def test_a_child_older_than_the_mother_is_not_clean(self) -> None:
        tree = whole(person("W", "Rosa /Papoila/", "F", "BIRT 1750"), person("C", "Joana /Papoila/", "F", "BIRT 1700"), family("F", "", "W", "C"))
        code, result = self.audit(tree)
        self.assertEqual((code, result["clean"], result["structure_ok"]), (1, False, True))
        self.assertIn("Rosa", result["probable_errors"][0])

    def test_faults_in_single_lines_are_listed_and_the_file_is_not_clean(self) -> None:
        tree = whole(
            person("A", "Anselmo /Ventoinha/", "M", "BIRT 1700", "+2 DATE 1701", "+2 SOUR @S1@", "+4 PAGE 5", "+1 NOTE @N1@", "+1 NOTE @N2@"), "0 @S1@ SOUR\n1 TITL Baptisms", "0 @S1@ SOUR\n1 TITL Burials",
        )
        code, result = self.audit(tree)
        self.assertEqual((code, result["clean"], result["structure_ok"]), (1, False, True))
        self.assertEqual([text.split(". ")[0] for text in result["line_faults"]], [
            "No such record in the file: @A@ NOTE @N1@", "No such record in the file: @A@ NOTE @N2@", "DATE or PLAC twice in one event: @A@ BIRT DATE",
            "Jump in the level numbers: @A@ BIRT SOUR PAGE", "One number for two records: @S1@",
        ])
        code, result = self.audit(whole(person("A", "Anselmo /Ventoinha/", "M", "BIRT 1700", "+1 FAMC @F9@")))
        self.assertEqual((code, len(result["broken_pointers"]), result["line_faults"]), (2, 1, []))  # said once

    def test_a_letter_that_is_cut_in_two_is_named(self) -> None:
        cut = b"0 HEAD\n1 CHAR UTF-8\n0 @I1@ INDI\n1 NAME Ana\n1 NOTE Jo\xc3\n2 CONC \xa3o\n0 TRLR\n"
        code, result = self.audit(cut)
        self.assertEqual(code, 2)
        self.assertIn("@I1@", result["file_faults"][0])

    def test_an_old_file_in_windows_1252_has_no_cut_letters(self) -> None:
        old = "0 HEAD\n1 CHAR ANSI\n0 @I1@ INDI\n1 NAME Ana\n1 DEAT\n2 DATE 1760\n1 NOTE Jo\n2 CONC ão da Conceição\n0 TRLR\n".encode("cp1252")
        self.assertEqual(self.audit(old)[1]["file_faults"], [])
        self.assertIn("@I1@", self.audit(old.decode("cp1252").encode().replace(b"\n2 CONC \xc3\xa3", b"\xc3\n2 CONC \xa3"))[1]["file_faults"][0])

    def test_a_file_without_an_end_or_without_people(self) -> None:
        self.assertIn("cut off", self.audit(village(3).replace(b"0 TRLR", b""))[1]["file_faults"][0])
        self.assertEqual(self.audit(village(3).replace(b"\n", b"\r"))[1]["file_faults"], [])
        self.assertIn("no person", self.audit(gedcom())[1]["file_faults"][0])

    def test_two_files_joined_to_one_leave_a_mark_inside(self) -> None:
        """Without a word about the mark, the check named missing people and somebody who was their own ancestor."""
        tree = gedcom(person("A", "Rosa /Papoila/", "F", "+1 FAMS @F@"), person("B", "Gil /Papoila/", "M", "+1 FAMC @F@"), family("F", "", "A", "B"))
        mark = "\ufeff".encode()
        for raw, faults in ((tree, 0), (mark + tree, 0), (tree.replace(b"0 @B@", mark + b"0 @B@"), 1)):
            result = self.audit(raw)[1]
            self.assertEqual((len(result["file_faults"]), result["broken_pointers"], result["reciprocity_errors"], result["cycles"]), (faults, [], [], []))
        self.assertIn(f"stands in line {tree[:tree.index(b'0 @B@')].count(bytes([10])) + 1}. Somebody joined two files.", result["file_faults"][0])


class UndoTests(TreeCase):
    def undo(self, before: bytes, after: bytes) -> None:
        old, new, patch = self.file("old.ged", before), self.file("new.ged", after), str(self.dir / "undo.gz")
        self.assertEqual(self.run_tool("create-patch", "--before", old, "--after", new, "--out", patch)[0], 0)
        self.assertEqual(gh.reconstruct_before(Path(new), Path(patch)), before)
        self.assertEqual(self.run_tool("verify-patch", "--after", new, "--patch", patch)[0], 0)

    def test_damaged_bytes_and_other_line_ends_come_back_exactly(self) -> None:
        self.undo(b"0 HEAD\r\n0 @I1@ INDI\r\n1 NOTE Jo\xc3\r\n2 CONC \xa3o\x85\r\n0 TRLR", b"0 HEAD\n0 @I1@ INDI\n1 NOTE Jo\xc3\xa3o\n0 TRLR\n")

    def test_an_undo_file_of_another_change_is_kept(self) -> None:
        self.undo(village(5), village(4))
        code, text = self.run_tool("create-patch", "--before", self.file("a", village(9)), "--after", self.file("b", village(8)), "--out", str(self.dir / "undo.gz"))
        self.assertEqual(code, 2)
        self.assertIn("NOT DONE", text)
        self.assertEqual(gh.reconstruct_before(Path(self.file("new.ged", village(4))), self.dir / "undo.gz"), village(5))

    def test_an_undo_file_works_only_on_its_own_version(self) -> None:
        self.undo(village(5), village(4))
        code, text = self.run_tool("verify-patch", "--after", self.file("other.ged", village(3)), "--patch", str(self.dir / "undo.gz"))
        self.assertEqual(code, 2)
        self.assertIn("not the version to which this undo file belongs", text)

    def test_a_damaged_undo_file_is_refused_with_its_name(self) -> None:
        self.undo(village(5), village(4))
        patch, new = self.dir / "undo.gz", self.file("new.ged", village(4))
        good = patch.read_bytes()
        damaged = [good[:i] + bytes([good[i] ^ 0xFF]) + good[i + 1:] for i in range(10, len(good))]  # the first ten bytes hold only the time
        for content in (*damaged, b"", good[:-9], *(gzip.compress(text) for text in (b"[]", b"{}", b"null", b"1", b"\"ops\""))):
            patch.write_bytes(content)
            code, text = self.run_tool("verify-patch", "--after", new, "--patch", str(patch))
            self.assertEqual(code, 2)
            self.assertIn(f"NOT DONE: {patch} is not an undo file", text)

    def test_a_large_tree_takes_seconds(self) -> None:
        old = village(15000)
        new = old.replace(b"BIRT", b"BAPM", 40).replace(b"1700", b"1701", 900)
        start = time.monotonic()
        self.undo(old, new)
        self.assertLess(time.monotonic() - start, 15)


if __name__ == "__main__":
    unittest.main()
