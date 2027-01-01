"""Tests for tree-check. All families are invented."""
from datetime import date
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import random
import re
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gedcom_model as gm  # noqa: E402
import named_relatives as nr  # noqa: E402
import text_facts as tf  # noqa: E402
import tree_check as tc  # noqa: E402
import tree_rules as tr  # noqa: E402

TODAY = date(2026, 1, 1)


def year_of(day: int) -> int:
    """Gregorian year of a day number."""
    return date.fromordinal(day - 1721425).year


def person(xref: str, name: str, sex: str, *facts: str) -> str:
    """`facts` are "TAG date" for events and "+LEVEL TAG value" for raw lines."""
    lines = [f"0 @{xref}@ INDI", f"1 NAME {name}", f"1 SEX {sex}"]
    for fact in facts:
        if fact.startswith("+"):
            lines.append(fact[1:])
        else:
            tag, _, when = fact.partition(" ")
            lines += [f"1 {tag}", f"2 DATE {when}"]
    return "\n".join(lines)


def family(xref: str, husband: str, wife: str, *children: str, wedding: str = "", extra: tuple = ()) -> str:
    lines = [f"0 @{xref}@ FAM"]
    lines += [f"1 HUSB @{husband}@"] * bool(husband) + [f"1 WIFE @{wife}@"] * bool(wife)
    lines += [f"1 CHIL @{child}@" for child in children]
    lines += ["1 MARR", f"2 DATE {wedding}"] if wedding else []
    return "\n".join([*lines, *extra])


def gedcom(*records: str) -> bytes:
    return "\n".join(["0 HEAD", "1 CHAR UTF-8", *records, "0 TRLR", ""]).encode("utf-8")


def check(*records: str, **options) -> dict:
    return tc.check_tree(gedcom(*records), today=TODAY, **options)


def found(report: dict, *levels: str) -> set[str]:
    return {f["test"] for f in report["findings"] if not levels or f["level"] in levels}


def one(report: dict, test: str) -> dict:
    items = [f for f in report["findings"] if f["test"] == test]
    if len(items) != 1:
        raise AssertionError(f"expected one {test}, found {[f['message'] for f in items]}")
    return items[0]


COUPLE = (
    person("H", "Anselmo /Ventoinha/", "M", "BIRT 3 FEB 1700", "DEAT 9 SEP 1770"),
    person("W", "Quitéria /Papoila/", "F", "BIRT 8 MAR 1705", "DEAT 2 OCT 1775"),
)


def household(*children: str, wedding: str = "4 MAY 1725", **options) -> dict:
    ids = [child.split("@")[1] for child in children]
    return check(*COUPLE, *children, family("F", "H", "W", *ids, wedding=wedding), **options)


class DateTests(unittest.TestCase):
    def bounds(self, raw: str) -> tuple:
        value = gm.parse_date(raw)
        return (
            None if value.low == gm.OPEN_LOW else year_of(value.low),
            None if value.high == gm.OPEN_HIGH else year_of(value.high), value.exact, value.approx,
        )

    def test_every_gedcom_date_form_keeps_its_own_bounds(self) -> None:
        cases = {
            "12 MAY 1750": (1750, 1750, True, False), "MAY 1750": (1750, 1750, False, False), "1750": (1750, 1750, False, False),
            "BEF 1750": (None, 1750, False, False), "AFT 3 MAR 1750": (1750, None, False, False),
            "BET 1740 AND 1750": (1740, 1750, False, False), "FROM 1740 TO 1750": (1740, 1750, False, False),
            "ABT 1750": (1740, 1760, False, True), "EST 1750": (1740, 1760, False, True), "CAL 1750": (1740, 1760, False, True),
            "INT 1750 (about fifty years old)": (1740, 1760, False, True), "1750?": (1740, 1760, False, True),
            "11 FEB 1731/32": (1732, 1732, True, False), "1699/00": (1699, 1700, False, False),
            "2 de março de 1801": (1801, 1801, True, False), "1801-03-02": (1801, 1801, True, False), "14/05/1750": (1750, 1750, True, False),
            "04/05/1750": (1750, 1750, False, False), "antes de 1750": (None, 1750, False, False),
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(self.bounds(raw), expected)

    def test_julian_and_gregorian_days_are_compared_on_one_scale(self) -> None:
        self.assertEqual(gm.parse_date("@#DJULIAN@ 5 OCT 1582").low, gm.parse_date("15 OCT 1582").low)

    def test_phrases_and_nonsense_stay_open_instead_of_guessed(self) -> None:
        for raw in ("(unknown)", "Easter", "17??", "", "32 FOO 1750"):
            with self.subTest(raw=raw):
                self.assertFalse(gm.parse_date(raw).known)


class YearsTests(unittest.TestCase):
    def test_a_year_ends_on_the_birthday(self) -> None:
        """Counted in days, somebody is 13.999 years old on the 14th birthday."""
        def years(first: str, last: str) -> float:
            return gm.years_between(gm.parse_date(first).low, gm.parse_date(last).low)
        self.assertEqual(years("3 MAR 1697", "3 MAR 1711"), 14)
        self.assertEqual(int(years("3 MAR 1697", "2 MAR 1711")), 13)
        self.assertEqual(years("29 FEB 1696", "1 MAR 1710"), 14)
        self.assertEqual(years("3 MAR 1711", "3 MAR 1697"), -14)
        self.assertLess(years("3 MAR 1697", "4 MAR 1697"), 0.01)
        self.assertGreater(gm.years_between(0, gm.OPEN_HIGH), 10 ** 6)
        for born, sure in (("3 MAR 1711", False), ("2 MAR 1711", True)):
            report = check(person("H", "Rui /Papoila/", "M", "BIRT 3 MAR 1697"), person("C", "Ana /Papoila/", "F", f"BIRT {born}"), family("F", "H", "", "C"))
            self.assertEqual(one(report, "parent-age")["level"], "error" if sure else "review")


    def test_open_sides_and_every_day_of_four_years(self) -> None:
        self.assertAlmostEqual(gm.years_between(gm.OPEN_LOW, 0), -gm.OPEN_LOW / gm.YEAR)
        self.assertAlmostEqual(gm.years_between(0, gm.OPEN_LOW), gm.OPEN_LOW / gm.YEAR)
        for born in ("29 FEB 1696", "28 FEB 1697", "1 MAR 1696", "31 DEC 1699"):
            day = gm.parse_date(born).low
            ages = [gm.years_between(day, day + n) for n in range(1500)]
            self.assertTrue(all(one < other for one, other in zip(ages, ages[1:])), "every day somebody is a little older")


class NameTests(unittest.TestCase):
    def test_old_portuguese_spellings_and_abbreviations_compare_equal(self) -> None:
        for old, modern in (
            ("M.el Frz", "Manuel Fernandes"), ("Manoel Fernandez", "Manuel Fernandes"), ("Ant.o Glz", "António Gonçalves"),
            ("Ant.º Roiz", "António Rodrigues"), ("M.a da S.a", "Maria da Silva"), ("Fr.co Per.a", "Francisco Pereira"),
            ("Joam Baptista", "João Batista"), ("Catherina de Sousa", "Catarina de Souza"), ("Izabel Ferr.a", "Isabel Ferreira"),
            ("D.os Miz", "Domingos Martins"), ("Anna Corrêa", "Ana Correia"), ("Sebastiam Simoens", "Sebastião Simões"),
        ):
            with self.subTest(old=old):
                self.assertEqual(gm.name_key(old).full, gm.name_key(modern).full)

    def test_letters_that_old_hands_used_for_each_other(self) -> None:
        """I for J, V for U, an H that nobody hears, and the short forms of the parish books."""
        for old, modern in (
            ("Ioam Melro", "João Melro"), ("Rui Iorze", "Rui Jorge"), ("Vrsula Guomes", "Úrsula Gomes"), ("Uicente Uelho", "Vicente Velho"), ("Hyeronima da Crux", "Jerónima da Cruz"),
            ("Lianor Melro", "Leonor Melro"), ("Xpão Melro", "Cristóvão Melro"), ("Thareza Melro", "Teresa Melro"), ("Rui D.es", "Rui Domingues"), ("Jgnacio Montr.o", "Inácio Monteiro"), ("Brites Oliur.a", "Beatriz Oliveira"),
            ("Simã M.des", "Simão Mendes"), ("Sebastiã de Saã", "Sebastião de Sá"), ("Jusefhe da Conc.am", "José da Conceição"), ("Franc.a Carv.a", "Francisca Carvalha"), ("Bertholameu Rod.s", "Bartolomeu Rodrigues"),
            ("D.or Ant.o Papoila", "António Papoila"), ("Capp.am Hyer.o Papoila", "Jerónimo Papoila"), ("Simo\u0303es Papoila", "Simões Papoila"),
            ("Pasqual Dasilua", "Pascoal da Silva"), ("Marsalina Fonsequa", "Marcelina Fonseca"), ("Zita Doliur.a", "Zita de Oliveira"), ("Rui Gles", "Rui Gonçalves"), ("Ivo Coresma", "Ivo Quaresma"),
        ):
            with self.subTest(old=old):
                self.assertEqual(gm.name_key(old).full, gm.name_key(modern).full)
        for one, other in (("Ana Vidal", "Ana Vital"), ("Ivo Melro", "Joel Melro"), ("Urbano Pisco", "Vitorino Pisco"), ("Leandro Pisco", "Leonor Pisco")):
            self.assertNotEqual(gm.name_key(one).full, gm.name_key(other).full, one)

    def test_short_forms_that_hid_weddings_from_a_search(self) -> None:
        """Each of them stands at least eight times in 54,000 lines of real lists of acts."""
        for old, modern in (
            ("Jam Enes", "João Anes"), ("Y.o Priz", "João Pires"), ("Iz.a Jorie", "Isabel Jorge"), ("Alu.o Friz", "Álvaro Fernandes"), ("Bastiam Alures", "Sebastião Alves"),
            ("Magda Gomcalues", "Madalena Gonçalves"), ("Amdre P.es", "André Pires"), ("Cat.ra Vaaz", "Catarina Vaz"), ("Ign.o Mor.a", "Inácio Moreira"), ("Di.o Corra", "Diogo Correia"),
            ("M.ria Marges", "Maria Marques"), ("B.meu Gls", "Bartolomeu Gonçalves"), ("Thomee Sosa", "Tomé Sousa"), ("Lour.ca Dolivra", "Lourença de Oliveira"), ("Franc.co Riz", "Francisco Rodrigues"),
            ("R.do P.e Ivo Melro", "Ivo Melro"), ("Fernãdo Martĩs", "Fernando Martins"),
        ):
            with self.subTest(old=old):
                self.assertEqual(gm.name_key(old).full, gm.name_key(modern).full)

    def test_some_short_forms_are_first_names_only(self) -> None:
        """"D.o" was lost as the word "do", and then the surname stood as the first name."""
        for old, modern in (("D.o Melro", "Diogo Melro"), ("P.e D.o Melro", "Diogo Melro"), ("C.a Pisco", "Catarina Pisco"), ("R.o Pisco", "Rodrigo Pisco"), ("Martim Pisco", "Martinho Pisco")):
            with self.subTest(old=old):
                self.assertEqual(gm.name_key(old).full, gm.name_key(modern).full)
        self.assertEqual(gm.name_key("Rui d.o Melro").full, gm.name_key("Rui do Melro").full)
        self.assertNotIn("catarina", gm.name_key("Ana da C.a").full)
        self.assertIn("martim", gm.name_key("Ana Martim").full)

    def test_a_raised_ending_stands_for_eira_or_eiro(self) -> None:
        for short, whole in (("Camarn.ra", "Camarneira"), ("Pinhr.o", "Pinheiro"), ("Caldr.a", "Caldeira"), ("Silu.ra", "Silveira"), ("Fig.ra", "Figueira"), ("Siq.ra", "Siqueira")):
            self.assertEqual(gm.fold_word(short), gm.fold_word(whole), short)
        for short, whole in (("Pedr.a", "Pedra"), ("Mour.a", "Moura"), ("Serr.a", "Serra"), ("Barb.ra", "Bárbara"), ("Leand.ro", "Leandro"), ("Cast.ro", "Castro"), ("Ped.ro", "Pedro"), ("Alu.ro", "Álvaro")):
            self.assertEqual(gm.fold_word(short), gm.fold_word(whole), short)

    def test_words_that_sound_the_same_are_alike(self) -> None:
        for one, other in (("felepa", "filipa"), ("bentura", "ventura"), ("conseisao", "conceicao"), ("geronima", "jeronima"), ("lourenco", "lourenso"), (gm.fold_word("Loyza"), gm.fold_word("Luísa"))):
            self.assertTrue(gm.alike(one, other), one)
        for one, other in (("maria", "marta"), ("domingo", "domingas"), ("rosa", "roca"), ("ventoinha", "ventura")):
            self.assertFalse(gm.alike(one, other), one)

    def test_first_names_and_surname_by_the_slashes(self) -> None:
        for raw, parts in (
                ("Lia Graça /Ventoinha/", ("Lia Graça", "Ventoinha", "")), ("/Mo/ Fengche", ("Fengche", "Mo", "")), ("/Ventoinha/ Lia Graça", ("Lia Graça", "Ventoinha", "")),
                ("Tomé /Papoila/ Junior", ("Tomé", "Papoila", "Junior")), ("/Papoila/", ("", "Papoila", "")), ("/Papoila/ Junior", ("", "Papoila", "Junior")), ("Lia Ventoinha", ("Lia Ventoinha", "", ""))):
            with self.subTest(raw=raw):
                self.assertEqual(gm.name_parts(raw), parts)
        self.assertEqual(gm.name_key("/Ventoinha/ Lia Graça").full, gm.name_key("Lia Graça /Ventoinha/").full)
        self.assertEqual(gm.name_key("/Mo/ Fengche").first, "fengche")

    def test_what_tells_namesakes_apart_is_kept(self) -> None:
        self.assertEqual(gm.name_key("Tomé Papoila, o moço").marks, {"moco"})
        self.assertEqual(gm.name_key("Tomé 2.º /Papoila/").marks, {"2"})
        self.assertFalse(gm.name_key("/Papoila/").usable)
        self.assertFalse(gm.name_key("Ana /Desconhecida/").usable)


class DateRuleTests(unittest.TestCase):
    def test_equal_dates_of_brothers_and_sisters(self) -> None:
        """One equal death date can be true. Two equal kinds of date are a copy."""
        def pair(second_birth: str) -> dict:
            return one(household(
                person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 19 MAY 1790"),
                person("B", "Rosa /Ventoinha/", "F", f"BIRT {second_birth}", "DEAT 19 MAY 1790"),
            ), "same-date-relatives")
        self.assertEqual(pair("1 JUN 1729")["level"], "review")
        both = pair("1 JUN 1726")
        self.assertEqual((both["level"], both["records"]), ("error", ["@A@", "@B@", "@F@"]))
        self.assertIn("birth date (1 JUN 1726) and death date (19 MAY 1790)", both["message"])

    def test_small_children_can_die_on_one_day(self) -> None:
        def note(*tecla: str) -> str:
            tomé = person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1750", "DEAT 19 MAY 1752")
            return one(household(tomé, person("B", "Tecla /Ventoinha/", "F", "DEAT 19 MAY 1752", *tecla), wedding=""), "same-date-relatives")["message"]
        self.assertIn("small children", note("BIRT 1 JUN 1751"))
        self.assertIn("small children", note())
        self.assertNotIn("small children", note("BIRT 1 JUN 1730"))

    def test_twins_are_for_review_and_a_note_about_twins_settles_it(self) -> None:
        rosa = person("A", "Rosa /Ventoinha/", "F", "BIRT 1 JUN 1726", "DEAT 1 JAN 1790")
        tecla = person("B", "Tecla /Ventoinha/", "F", "BIRT 1 JUN 1726", "DEAT 1 JAN 1791")
        self.assertEqual(one(household(rosa, tecla), "same-date-relatives")["level"], "review")
        self.assertNotIn("same-date-relatives", found(household(rosa, tecla + "\n1 NOTE Gémea de Rosa")))

    def test_couple_and_parent_with_child_sharing_a_date(self) -> None:
        report = check(
            person("H", "Anselmo /Ventoinha/", "M", "BIRT 3 FEB 1700", "DEAT 9 SEP 1770"),
            person("W", "Quitéria /Papoila/", "F", "BIRT 3 FEB 1700", "DEAT 1 SEP 1771"),
            person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 9 SEP 1770"), family("F", "H", "W", "A"),
        )
        items = {tuple(f["records"]): f["level"] for f in report["findings"] if f["test"] == "same-date-relatives"}
        self.assertEqual(items, {("@H@", "@W@", "@F@"): "review", ("@H@", "@A@", "@F@"): "review"})
        self.assertIn("An accident, a war or an epidemic can explain it", str(report["findings"]))
        both = check(
            person("H", "Anselmo /Ventoinha/", "M", "BIRT 3 FEB 1700", "DEAT 9 SEP 1770"), person("A", "Tomé /Ventoinha/", "M", "BIRT 3 FEB 1700", "DEAT 9 SEP 1770"), family("F", "H", "", "A"))
        self.assertEqual(one(both, "same-date-relatives")["level"], "error")

    def test_twins_who_died_on_one_day(self) -> None:
        def twins(*note: str) -> dict:
            return one(household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 9 SEP 1740", *note), person("B", "Ana /Ventoinha/", "F", "BIRT 1 JUN 1726", "DEAT 9 SEP 1740")), "same-date-relatives")
        self.assertEqual(twins()["level"], "error")
        explained = twins("+1 NOTE Twin brother. Both died of smallpox on the same day.")
        self.assertEqual(explained["level"], "review")
        self.assertNotIn("birth date", explained["message"])

    def test_birth_one_year_before_the_baptism(self) -> None:
        report = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 5 JUN 1730", "BAPM 5 JUN 1731", "DEAT 1790"))
        self.assertEqual(one(report, "birth-baptism-year")["level"], "review")
        self.assertNotIn("event-order", found(report))
        for grown_up in ("+1 NOTE Baptized as an adult, aged 20 years.", "+2 AGE 20y"):
            with self.subTest(grown_up):
                convert = check(person("A", "Tomé /Ventoinha/", "M", "BIRT 5 JUN 1730", "BAPM 5 JUN 1750", grown_up, "DEAT 1790"))
                self.assertEqual(found(convert, "error", "review"), set())
        same = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 5 JUN 1730", "CHR 5 JUN 1730", "DEAT 1790"))
        self.assertEqual(one(same, "birth-is-baptism")["level"], "advice")
        self.assertEqual(found(same, "error", "review"), set())

    def test_order_of_events(self) -> None:
        wrong = {
            "baptism before birth": ("BIRT 9 JUN 1730", "BAPM 1 JUN 1730", "DEAT 1790"),
            "burial before death": ("BIRT 1730", "DEAT 9 JUN 1790", "BURI 1 JUN 1790"),
            "death before birth": ("BIRT 1730", "DEAT 1729"),
            "census after burial": ("BIRT 1730", "BURI 1 JUN 1790", "CENS 1801"),
        }
        for name, facts in wrong.items():
            with self.subTest(name=name):
                self.assertEqual(one(household(person("A", "Tomé /Ventoinha/", "M", *facts)), "event-order")["level"], "error")
        for facts, clash in (
                (("BIRT 1730", "DEAT 9 JUN 1790", "PROB 1 JUN 1790"), "probate (1 JUN 1790) stands before the death (9 JUN 1790)"),
                (("BIRT 1730", "PROB 1 JUN 1729"), "probate (1 JUN 1729) stands before the birth (1730)"), (("PROB 1 JUN 1790", "CENS 1801"), "census (1801) stands after the probate (1 JUN 1790)")):
            self.assertIn(clash, one(check(person("A", "Tomé /Ventoinha/", "M", *facts)), "event-order")["message"])
        fine = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1730", "BAPM 1730", "DEAT 1 JUN 1790", "BURI 2 JUN 1790", "PROB 1792"))
        self.assertEqual(found(fine, "error", "review"), set())

    def test_an_approximate_date_never_makes_an_error(self) -> None:
        near = household(person("A", "Tomé /Ventoinha/", "M", "BIRT ABT 1750", "BAPM 3 MAR 1745", "DEAT ABT 1790"), wedding="")
        self.assertEqual(found(near, "error", "review"), set())
        far = household(person("A", "Tomé /Ventoinha/", "M", "BIRT EST 1750", "BAPM 3 MAR 1726", "DEAT ABT 1790"))
        self.assertEqual(one(far, "event-order")["level"], "review")

    def test_a_bounded_date_makes_an_error_only_when_the_bound_is_broken(self) -> None:
        def child(death: str) -> dict:
            return check(
                person("H", "Anselmo /Ventoinha/", "M", "BIRT 1700", f"DEAT {death}"), person("A", "Tomé /Ventoinha/", "M", "BIRT 1740", "DEAT 1790"),
                family("F", "H", "", "A"),
            )
        self.assertEqual(one(child("BEF 1735"), "born-after-parent-death")["level"], "error")
        for harmless in ("BEF 1741", "AFT 1735", "BET 1730 AND 1750"):
            with self.subTest(death=harmless):
                self.assertEqual(found(child(harmless), "error", "review"), set())

    def test_a_baptism_long_after_the_birth(self) -> None:
        def baptised(birth: str, baptism: str) -> dict:
            return household(person("A", "Tomé /Ventoinha/", "M", f"BIRT {birth}", f"BAPM {baptism}", "DEAT 1890"), wedding="")
        self.assertEqual(one(baptised("3 MAR 1801", "9 JUN 1801"), "late-baptism")["level"], "review")
        self.assertNotIn("late-baptism", found(baptised("3 MAR 1801", "20 APR 1801")))
        self.assertNotIn("late-baptism", found(baptised("3 MAR 1861", "9 JUN 1862")))
        self.assertNotIn("late-baptism", found(baptised("3 MAR 1801", "3 MAR 1802")))  # that is birth-baptism-year

    def test_a_birth_before_a_year_and_a_baptism_long_after_it(self) -> None:
        """No check said anything about BEF 1700 with a baptism of 1730."""
        def message(birth: str, baptism: str, *more: str) -> str:
            report = check(person("A", "Tomé /Ventoinha/", "M", f"BIRT {birth}", f"BAPM {baptism}", *more))
            return one(report, "late-baptism")["message"] if "late-baptism" in found(report) else ""

        for birth, baptism, wait in (("BEF 1700", "5 JUN 1730", "at least 29 years"), ("1700", "5 JUN 1730", "at least 29 years"), ("BEF 1731", "ABT 1744", "at least 2 years"),
                                     ("1 MAY 1700", "1730", "at least 29 years"), ("BEF 5 JUN 1729", "7 JUN 1730", "at least 1 year after")):
            self.assertIn(f"was baptized {wait}", message(birth, baptism, "DEAT 1795"), (birth, baptism))
        for birth, baptism in (("BEF 1700", "5 JUN 1700"), ("BEF 5 JUN 1729", "6 JUN 1730"), ("BEF 1731", "ABT 1740"), ("AFT 1700", "5 JUN 1730"), ("BEF 1850", "5 JUN 1860")):
            self.assertEqual(message(birth, baptism, "DEAT 1870"), "", (birth, baptism))
        self.assertEqual(message("BEF 1700", "5 JUN 1730", "DEAT 1795", "+1 NOTE Baptized as an adult."), "")
        hidden = message("BEF 1700", "5 JUN 1977")
        self.assertIn("@A@ (possibly living) was baptized long after the birth: date hidden.", hidden)

    def test_a_dead_child_has_no_husband_or_wife(self) -> None:
        def husband(birth: str, death: str) -> dict:
            return check(person("H", "Anselmo /Ventoinha/", "M", f"BIRT {birth}", f"DEAT {death}"), COUPLE[1], family("F", "H", "W"))
        self.assertEqual(one(husband("3 FEB 1700", "9 SEP 1703"), "died-as-child")["level"], "error")
        self.assertEqual(one(husband("ABT 1702", "9 SEP 1703"), "died-as-child")["level"], "review")
        self.assertNotIn("died-as-child", found(husband("3 FEB 1700", "9 SEP 1723")))
        self.assertIn("died before the age of 13", one(husband("3 FEB 1700", "9 SEP 1712"), "died-as-child")["message"])  # a husband is 14 years old
        self.assertNotIn("died-as-child", found(household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 3 JUN 1728"))))

    def test_a_date_on_hold_is_tested_but_never_proves_an_error(self) -> None:
        def mother(*birth: str) -> dict:
            return check(
                person("W", "Quitéria /Papoila/", "F", *birth, "DEAT 2 OCT 1775"), person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1790"),
                family("F", "", "W", "A"),
            )
        self.assertEqual(one(mother("BIRT 8 MAR 1719"), "parent-age")["level"], "error")
        held = one(mother("+1 BIRT", "+2 _DISPUTED_DATE 8 MAR 1719"), "parent-age")
        self.assertEqual(held["level"], "review")
        self.assertIn("a date on hold", held["message"])

    def test_a_day_that_does_not_exist(self) -> None:
        report = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 30 FEB 1730", "DEAT 1790"))
        self.assertEqual(one(report, "impossible-date")["level"], "error")


class OpenDateTests(unittest.TestCase):
    """A birth "before" a day, or a death "after" one, is open on one side. The baptism and the burial close it."""

    TWO_DATES = "BIRT 5 JUN 1730", "BAPM 5 JUN 1730"
    AS_ADVISED = "BIRT BEF 6 JUN 1730", "BAPM 5 JUN 1730"

    def test_no_contradiction_disappears_when_the_advice_is_followed(self) -> None:
        mother, father = person("W", "Quitéria /Papoila/", "F", "BIRT 8 MAR 1705", "DEAT 2 OCT 1775"), COUPLE[0]
        groom = person("G", "Ivo /Melro/", "M", "BIRT 1725", "DEAT 1790")
        cases = {
            "born-after-parent-death": (father, person("W", "Quitéria /Papoila/", "F", "BIRT 1700", "DEAT 3 MAR 1720"), ()),
            "parent-age": (father, person("W", "Quitéria /Papoila/", "F", "BIRT 1725", "DEAT 1775"), ()),
            "births-too-close": (father, mother, (person("B", "Rosa /Ventoinha/", "F", "BIRT 1 SEP 1730", "DEAT 1790"),)),
            "births-too-far-apart": (father, mother, (person("B", "Rosa /Ventoinha/", "F", "BIRT 1 SEP 1762", "DEAT 1790"),)),
            "born-long-after-wedding": (father, mother, (), "4 MAY 1697"),
            "died-as-child": (father, mother, (groom, family("F2", "G", "A")), "", "DEAT 1735"),
            "marriage-age": (father, mother, (groom, family("F2", "G", "A", wedding="3 MAY 1740")), "", "DEAT 1790"),
            "lifespan": (father, mother, (), "", "DEAT 1840"),
            "other-marriage": (father, mother, (groom, family("F2", "G", "W", wedding="3 MAY 1728"))),
        }
        for test, (him, her, others, *more) in cases.items():
            wedding, *facts = more or [""]
            kids = ["A", *(["B"] if others and "@B@" in others[0] else [])]
            with self.subTest(test):
                before, after = (
                    found(check(him, her, person("A", "Tecla /Ventoinha/", "F", *dates, *facts), *others, family("F", "H", "W", *kids, wedding=wedding)))
                    for dates in (self.TWO_DATES, self.AS_ADVISED)
                )
                self.assertIn(test, before)
                self.assertEqual(before - after, {"birth-is-baptism"})

    def test_how_a_birth_and_a_baptism_go_together(self) -> None:
        for facts, window in {
            ("BIRT BEF 6 JUN 1730", "BAPM 5 JUN 1730"): ("4 JUN 1729", "5 JUN 1730", False, True, "baptized 5 JUN 1730"),
            ("BIRT BEF 1 JUN 1730", "BAPM 5 JUN 1730"): ("4 JUN 1729", "1 JUN 1730", False, True, "baptized 5 JUN 1730"),
            ("BIRT AFT 1 JAN 1730", "BAPM 5 JUN 1730"): ("1 JAN 1730", "5 JUN 1730", True, True, "baptized 5 JUN 1730"),
            ("BIRT AFT 1 JAN 1729", "BAPM 5 JUN 1730"): ("4 JUN 1729", "5 JUN 1730", False, True, "baptized 5 JUN 1730"),
            ("BIRT BEF 1750", "BAPM ABT 1730"): ("31 DEC 1718", "31 DEC 1740", False, False, "baptized ABT 1730"),
            ("BIRT 1730", "BAPM 5 JUN 1730"): ("1 JAN 1730", "31 DEC 1730", True, True, "born 1730"),
            ("BAPM 5 JUN 1730",): ("4 JUN 1729", "5 JUN 1730", False, True, "baptized 5 JUN 1730"),
            ("BIRT BEF 1730", "BAPM BEF 1740"): ("1 JAN 1", "31 DEC 1730", True, True, "born BEF 1730"),
            ("BIRT BEF 1700", "BAPM 5 JUN 1730"): ("1 JAN 1", "31 DEC 1700", True, True, "born BEF 1700"),
        }.items():
            with self.subTest(facts):
                born = tr.Facts(gm.parse_tree(gedcom(person("A", "Tecla /Melro/", "F", *facts))), gm.day_of(TODAY)).born("@A@")
                self.assertEqual((gm.day_text(born.low), gm.day_text(born.high), born.low_sure, born.high_sure, born.text), window)

    def test_two_couples_of_one_name_whose_children_are_generations_apart(self) -> None:
        for dates in (("BAPM 5 JUN 1730",), ("BIRT BEF 6 JUN 1730", "BAPM 5 JUN 1730")):
            first = person("H", "Anselmo /Ventoinha/", "M"), person("W", "Quitéria /Papoila/", "F"), person("A", "Gil /Ventoinha/", "M", "BAPM 5 JUN 1650", "DEAT 1700"), family("F", "H", "W", "A")
            second = person("G", "Anselmo /Ventoinha/", "M"), person("V", "Quitéria /Papoila/", "F"), person("B", "Ivo /Ventoinha/", "M", *dates, "DEAT 1790"), family("F2", "G", "V", "B")
            with self.subTest(dates):
                self.assertNotIn("duplicate-couple", found(check(*first, *second)))

    def test_the_burial_closes_an_open_death(self) -> None:
        mother = person("W", "Quitéria /Papoila/", "F", "BIRT 1700", "DEAT AFT 1720", "BURI 5 MAY 1725")
        late = one(check(COUPLE[0], mother, person("A", "Tecla /Ventoinha/", "F", "BIRT 5 JUN 1735", "DEAT 1790"), family("F", "H", "W", "A")), "born-after-parent-death")
        self.assertIn("was dead at the birth of the only child: @A@ Tecla Ventoinha", late["message"])
        self.assertIn("(buried 5 MAY 1725) was dead", late["message"])

    def test_an_event_outside_a_life_with_an_open_end(self) -> None:
        for dates, clash in (
            (("BIRT BEF 6 JUN 1730", "BAPM 5 JUN 1730", "OCCU 1715", "DEAT 1790"), "before the baptism"),
            (("BIRT 1700", "DEAT AFT 1720", "BURI 5 MAY 1725", "RESI 1740"), "after the burial"),
        ):
            with self.subTest(clash):
                self.assertIn(clash, one(check(person("A", "Tecla /Melro/", "F", *dates)), "event-order")["message"])

    def test_a_grown_up_who_was_baptized_has_no_year_of_birth_from_that(self) -> None:
        mother = person("W", "Quitéria /Papoila/", "F", "BIRT 1660", "DEAT 3 MAR 1700")
        for words in (
            ("BAPM 5 JUN 1730", "+2 AGE 34y"), ("BAPM 5 JUN 1730", "+2 AGE 2y 3m"), ("BAPM 5 JUN 1730", "+1 NOTE A convert, 34 years old."), ("BAPM 5 JUN 1730", "+1 NOTE Baptized as an adult."),
            ("BAPM 5 JUN 1730", "+1 NOTE Catecúmeno."), ("BAPM 5 JUN 1730", "+1 NOTE baptized at the age of 2"), ("BIRT BEF 6 JUN 1730", "BAPM 5 JUN 1730", "+1 NOTE Baptismo de adulto"),
            *(("BAPM 5 JUN 1730", f"+1 NOTE {note}") for note in (
                "An adult slave, baptized in Vila Nova", "Adulto, foi baptizado nesta igreja", "Baptizado já adulto", "baptizado em idade adulta", "baptizada com 20 anos", "baptized at the age of 34", "baptized here, aged 20",
                "Baptized when he was 30 years old", "Baptized here as an adult", "Bautizada siendo adulta", "baptisé à l'âge adulte", "Als Erwachsener getauft", "battezzato da adulto")),
        ):
            with self.subTest(words):
                child = person("A", "Tecla /Ventoinha/", "F", *words, "OCCU 1725", "DEAT 1770")
                self.assertEqual(found(check(COUPLE[0], mother, child, family("F", "H", "W", "A"))) & {"born-after-parent-death", "parent-age", "event-order"}, set())
                report = household(child, person("B", "Rosa /Ventoinha/", "F", "BIRT 1 SEP 1730", "DEAT 1790"))
                self.assertNotIn("births-too-close", found(report))
                self.assertEqual(report["baptized_as_adults"], ["@A@"])
                self.assertIn("! 1 person baptized as an adult, by an age or a note, so the baptism sets no limit for the birth: @A@.", tc.format_report(report, 5))
        for words in (
            ("+2 AGE 1y",), ("+2 AGE 3d",), *((f"+1 NOTE {note}",) for note in (
                "Godparents: two adults of Vila Nova.", "Baptized here and died as an adult.", "Mother: an adult slave baptized in 1728.", "Convert this date from the old calendar.",
                "Her husband Gil, a convert, was of the Jewish faith.", "Baptized at home by an adult neighbour", "Perhaps baptized as an adult", "Was she baptized as an adult?", "Not baptized as an adult",
                "baptized at the age of 3 days", "baptized aged 1", "baptizada aos 20 de junho", "baptized, 2 years before the fire", "Her son was baptized as an adult")),
        ):
            with self.subTest(words):
                child = person("A", "Tecla /Ventoinha/", "F", "BAPM 5 JUN 1730", *words, "DEAT 1770")
                report = check(COUPLE[0], mother, child, family("F", "H", "W", "A"))
                self.assertIn("born-after-parent-death", found(report))
                self.assertEqual(report["baptized_as_adults"], [])
                self.assertNotIn("as an adult", tc.format_report(report, 5))

    def test_a_person_baptized_lately_is_not_dead_because_of_one_wrong_link(self) -> None:
        for dates in (("BIRT 5 JUN 1990", "BAPM 5 JUN 1990"), ("BIRT BEF 6 JUN 1990", "BAPM 5 JUN 1990")):
            report = check(*COUPLE, person("A", "Tecla /Ventoinha/", "F", *dates), family("F", "H", "W", "A"))
            with self.subTest(dates):
                self.assertIn("@A@", one(report, "maybe-living")["records"])
                self.assertNotIn("1990", json.dumps(report))
                # a mother of 1820 could have had a child until 1900, by the years alone
                report = check(person("W", "Rosa /Papoila/", "F", "BIRT 1820", "DEAT 1890"), person("A", "Tecla /Ventoinha/", "F", *dates), family("F", "", "W", "A"))
                self.assertIn("@A@", one(report, "maybe-living")["records"])

    def test_an_end_before_the_beginning_proves_nothing(self) -> None:
        swapped = gm.parse_date("BET 1730 AND 1700")
        self.assertFalse(swapped.sure)
        self.assertFalse(gm.parse_date("31 FEB 1700").sure)
        self.assertTrue(gm.parse_date("BET 1700 AND 1730").sure)
        self.assertEqual([gm.parse_date(raw).closed for raw in ("1700", "BEF 1700", "AFT 1700", "FROM 1700 TO 1710")], [True, False, False, True])

    def test_days_and_years_by_the_calendar(self) -> None:
        for raw, years, before in (("31 DEC 1714", 12, "31 DEC 1702"), ("29 FEB 1704", 4, "1 MAR 1700"), ("29 FEB 1704", 8, "29 FEB 1696"), ("3 MAY 0009", 12, "1 JAN 1"), ("3 MAY 0012", 12, "1 JAN 1"), ("3 MAY 0013", 12, "3 MAY 1"), ("7 FEB 1673", -105, "7 FEB 1778")):
            with self.subTest(raw=raw, years=years):
                self.assertEqual(gm.day_text(gm.years_earlier(gm.parse_date(raw).low, years)), before)
        self.assertEqual((gm.year_of(-5), gm.year_of(10 ** 9)), (1, 9999), "no year outside the calendar of Python stops a check")

    def test_an_adopted_child_is_no_child_by_birth(self) -> None:
        late = person("A", "Tecla /Ventoinha/", "F", "BIRT 5 JUN 1790", "DEAT 1850", "+1 ADOP", "+2 FAMC @F@", "+1 FAMC @F@")
        for child in (late, late.replace("\n1 FAMC @F@", "")):
            self.assertNotIn("born-after-parent-death", found(household(child)))
        self.assertIn("born-after-parent-death", found(household(late.replace("1 ADOP\n2 FAMC @F@\n", ""))))
        self.assertNotIn("born-after-parent-death", found(household(late.replace("2 FAMC @F@\n", ""))), "the only family is the one that adopted her")
        two = household(late.replace("2 FAMC @F@\n", "").replace("1 ADOP", "1 FAMC @F2@\n1 ADOP"), person("X", "Rui /Melro/", "M"), "0 @F2@ FAM\n1 HUSB @X@\n1 CHIL @A@")
        self.assertIn("born-after-parent-death", found(two), "nobody knows which family adopted her")


class CopiedBirthdayTests(unittest.TestCase):
    """Birth and baptism on one day: a copy, a custom, or a weak child."""

    DAYS = [f"{day} {month} {year}" for year in range(1730, 1740) for month in ("JAN", "MAR", "MAY", "JUL") for day in range(1, 29)]

    def child(self, n: int, gap: int, *more: str) -> str:
        born = self.DAYS[n]
        baptized = gm.day_text(gm.parse_date(born).low + gap)
        return person(f"A{n}", "Tomé /Ventoinha/", "M", f"BIRT {born}", f"BAPM {baptized}", "DEAT 1790", *more)

    def tree(self, same: int, next_day: int, later: int, *more: str) -> dict:
        gaps = [0] * same + [1] * next_day + [7] * later
        return check(*(self.child(n, gap) for n, gap in enumerate(gaps)), *more, only=["birth-is-baptism"])

    def test_only_a_heap_on_one_day_beside_children_who_waited_is_suspicious(self) -> None:
        for numbers, level in {
            (5, 0, 0): "advice", (30, 0, 0): "advice", (16, 4, 1): "advice", (76, 25, 5): "advice", (4, 0, 40): "advice", (5, 1, 40): "advice", (20, 9, 40): "advice",
            (5, 0, 9): "advice", (30, 12, 24): "advice", (30, 12, 25): "review", (5, 0, 10): "review", (6, 1, 40): "review", (22, 9, 40): "review",
        }.items():
            with self.subTest(same=numbers[0], next_day=numbers[1], later=numbers[2]):
                report = self.tree(*numbers)
                self.assertEqual(len(report["findings"]), numbers[0])
                self.assertEqual({f["level"] for f in report["findings"]}, {level})

    def test_a_baptism_after_months_says_nothing_about_the_custom(self) -> None:
        late = [self.child(n, 61) for n in range(60, 90)]
        self.assertEqual({f["level"] for f in self.tree(5, 0, 9, *late)["findings"]}, {"advice"})
        self.assertEqual({f["level"] for f in self.tree(5, 0, 9, self.child(60, 60))["findings"]}, {"review"})

    def test_the_message_gives_the_numbers_of_the_file(self) -> None:
        for next_day, words in ((0, "Nobody was baptized"), (1, "Only one was baptized"), (2, "Only 2 were baptized")):
            message = self.tree(9, next_day, 30)["findings"][0]["message"]
            self.assertIn(f"same date (1 JAN 1730), like 8 other people in this file. {words} the day after birth, but 30 later, so many of these birthdays may be copies of the baptism.", message)
        self.assertTrue(self.tree(4, 0, 30)["findings"][0]["message"].endswith("birth and baptism have the same date (1 JAN 1730)."))

    def test_a_proven_day_is_named_and_does_not_count_as_a_copy(self) -> None:
        proven = [self.child(n, 0, "+1 NOTE The act says: born and baptized the same day.") for n in range(100, 106)]
        report = self.tree(4, 0, 30, *proven)
        self.assertEqual([f["level"] for f in report["findings"]], ["advice"] * 10)
        self.assertEqual(sum(f["message"].endswith(". A note says that it was the same day.") for f in report["findings"]), 6)
        beside_copies = self.tree(5, 0, 30, *proven)["findings"]
        self.assertIn("like 4 other people", beside_copies[0]["message"])
        self.assertEqual({(f["level"], "A note says" in f["message"]) for f in beside_copies}, {("review", False), ("advice", True)})

    def test_one_day_in_two_calendars(self) -> None:
        old = person("J", "Tecla /Melro/", "F", "BIRT @#DJULIAN@ 1 JUN 1730", "BAPM 12 JUN 1730", "DEAT 1790")
        self.assertIn("birth-is-baptism", found(check(old)))

    def test_words_that_say_the_same_day(self) -> None:
        says = (
            "The act says: born and baptized the same day.", "Born 1 January 1730, baptized the same day (f. 5).", "Baptized on the day of birth", "He was born and baptized on 1 Jan 1730.",
            "Nasceu e foi baptizado no mesmo dia", "Nascida hoje e logo baptizada", "nascido no dito dia e baptizado", "nascida e baptizada a 1 de janeiro de 1730",
            "Born and baptized on 1 January", "Daughter of Anselmo and his wife Rosa, born and baptized the same day", "Filha de Tomé Melro e de sua mulher Ana, nasceu e foi baptizada no mesmo dia", "The child was born and baptized the same day",
            "né et baptisé le même jour", "Nacido y bautizado el mismo día.", "nato e battezzato lo stesso giorno", "Am selben Tag geboren und getauft", "eodem die natus et baptizatus",
        )
        silent = (
            "Born and baptized in Vila Nova.", "Born and baptized on 2 January", "Nascido e baptizado na freguesia de Vila Nova.", "Her brother was born and baptized the same day.", "Não nasceu e foi baptizada no mesmo dia",
            "WRONG: not born and baptized on one day. The act says born 1 JUN 1730.", "Born on the day of Saint Anthony and baptized 20 June", "Born and baptized at Quintã, today Tocha",
            "The tree has birth and baptism on the same day.", "Perhaps born and baptized the same day", "Born the same day as her cousin, baptized later", "Born 1 June and baptized 2 June 1726",
            "Baptized the same day as the wedding of her aunt; born 3 May", "He wasn't born and baptized the same day",
            "Her daughter Ana was born and baptized the same day.", "Her son, born and baptized on 4 May 1755, died young.", "Son Gil born and baptized the same day", "Born 4 May 1755 and baptized the same day",
            "Sua filha nasceu e foi baptizada no mesmo dia", "A filha Ana nasceu e foi baptizada no mesmo dia", "Son fils est né et baptisé le même jour", "Ihre Tochter wurde am selben Tag geboren und getauft",
            "Her husband Gil was born and baptized the same day.", "Mother: born and baptized the same day", "O marido nasceu e foi baptizado no mesmo dia",
            "Birth date taken from the baptism, same day.", "Birth and baptism were entered with the same day by the copyist.", "Born and baptized the same day? Look at the act.", "nascimento tirado do baptismo, mesmo dia",
        )
        for words, proven in (*((w, True) for w in says), *((w, False) for w in silent)):
            with self.subTest(words):
                item = one(check(self.child(0, 0, f"+1 NOTE {words}")), "birth-is-baptism")
                self.assertEqual("A note says" in item["message"], proven)

    def test_a_remark_in_the_record_of_a_whole_book_is_about_one_child(self) -> None:
        book = "0 @S1@ SOUR\n1 TITL Baptisms of Vila Nova, 1730-1740\n1 NOTE Entry 7: born and baptized the same day."
        alone = check(self.child(0, 0, "+1 SOUR @S1@"), book)
        self.assertIn("A note says", one(alone, "birth-is-baptism")["message"])
        several = check(*(self.child(n, 0, "+1 SOUR @S1@") for n in range(9)), book, only=["birth-is-baptism"])
        self.assertEqual([f for f in several["findings"] if "A note says" in f["message"]], [])
        self.assertEqual(len(several["findings"]), 9)

    def test_a_long_source_is_read_once(self) -> None:
        records = [self.child(n, 0, "+1 SOUR @S1@") for n in range(20)] + ["0 @S1@ SOUR\n1 TITL One act for all"]
        facts = tr.Facts(gm.parse_tree(gedcom(*[r.replace("1731", "1730") for r in records])), gm.day_of(TODAY))
        facts.__dict__["_whole_books"] = set()
        with patch.object(tr, "_born_and_baptized_on", wraps=tr._born_and_baptized_on) as read:
            list(tr.birth_baptism(facts))
        self.assertEqual([call.args[0] for call in read.call_args_list].count(facts.tree.sources["@S1@"]), 1)


class LooseLimitTests(unittest.TestCase):
    """A limit that was worked out from an older find, where a later one gives a closer limit."""

    def limits(self, *records: str, level: str = "advice") -> dict[str, str]:
        report = check(*records, only=["loose-limit"])
        self.assertEqual({f["level"] for f in report["findings"]} - {level}, set())
        return {f"{f['records'][0]} {'birth' if 'the birth is given' in f['message'] else 'death'}": f["message"] for f in report["findings"]}

    def parents(self, father: tuple[str, ...], mother: tuple[str, ...], *children: str, wedding: str = "", level: str = "advice") -> dict[str, str]:
        return self.limits(person("H", "Anselmo /Ventoinha/", "M", *father), person("W", "Quitéria /Papoila/", "F", *mother), *children,
                           family("F", "H", "W", *(c.split("@")[1] for c in children), wedding=wedding), level=level)

    TOME = person("A", "Tomé /Ventoinha/", "M", "BIRT 5 JUN 1730", "DEAT 1790")

    def test_what_to_write(self) -> None:
        """An exact day gives a day. What rests on a rule, such as the youngest age at a wedding, gives a whole year."""
        baptized = self.TOME.replace("1 BIRT", "1 BAPM")
        alone = lambda *facts: self.limits(person("H", "Ivo /Melro/", "M", *facts))  # noqa: E731
        for found_here, key, text in (
            (alone("BIRT BEF 1725", "BAPM 5 MAY 1702", "DEAT 1760"), "@H@ birth", "is given as BEF 1725, but the baptism (5 MAY 1702) gives a closer limit. If it is theirs, write BEF 6 MAY 1702."),
            (alone("BIRT BEF 1725", "BAPM 31 DEC 1702", "DEAT 1760"), "@H@ birth", "write BEF 1 JAN 1703."),
            (alone("BIRT BEF 1760", "DEAT 5 MAY 1730"), "@H@ birth", "but the death (5 MAY 1730) gives a closer limit. If it is theirs, write BEF 6 MAY 1730."),
            (alone("BIRT 3 MAY 1720", "DEAT AFT 1690"), "@H@ death", "but the birth (3 MAY 1720) gives a closer limit. If it is theirs, write AFT 2 MAY 1720."),
            (alone("BIRT 1700", "DEAT AFT 1720", "CENS 1745"), "@H@ death", "but the census (1745) gives a closer limit. If it is theirs, write AFT 31 DEC 1744."),
            (self.parents(("BIRT BEF 1725", "DEAT 1760"), ("DEAT 1760",), wedding="4 MAY 1725"), "@H@ birth", "but the wedding (4 MAY 1725) gives a closer limit. If it is theirs, write BEF 1712."),
            (self.parents(("DEAT 1760",), ("BIRT BEF 1725", "DEAT 1760"), wedding="4 MAY 1725"), "@W@ birth", "write BEF 1714."),
            (self.limits(person("U", "Lou /Melro/", "U", "BIRT BEF 1725", "DEAT 1760"), COUPLE[1], family("F", "U", "W", wedding="4 MAY 1725")), "@U@ birth", "write BEF 1714."),
            (self.parents(("BIRT 1700", "DEAT AFT 1720"), ("DEAT 1760",), wedding="4 MAY 1725"), "@H@ death", "write AFT 3 MAY 1725."),
            (self.parents(("DEAT 1760",), ("BIRT 1700", "DEAT AFT 1720"), self.TOME), "@W@ death", "but the child @A@ Tomé Ventoinha (born 5 JUN 1730) gives a closer limit. If it is theirs, write AFT 4 JUN 1730."),
            (self.parents(("BIRT 1700", "DEAT AFT 1720"), ("DEAT 1760",), self.TOME), "@H@ death", "write AFT 1728."),
            (self.parents(("DEAT 1760",), ("BIRT 1700", "DEAT AFT 1720"), baptized), "@W@ death", "(baptized 5 JUN 1730) gives a closer limit. If it is theirs, write AFT 1728."),
            (self.parents(("DEAT 1760",), ("BIRT BEF 1725", "DEAT 1760"), baptized), "@W@ birth", "write BEF 1718."),
            (self.parents(("BIRT BEF 1725", "DEAT 1760"), ("DEAT 1760",), baptized), "@H@ birth", "write BEF 1717."),
        ):
            with self.subTest(text):
                self.assertEqual(list(found_here), [key])
                self.assertIn(text, found_here[key])

    def test_what_was_written_is_silent_and_never_too_close(self) -> None:
        """Every day of a leap year and of the years around it, by every kind of record."""
        for raw in [gm.day_text(gm.parse_date("1 JAN 1727").low + 11 * n) for n in range(0, 134)]:
            day = gm.parse_date(raw).low
            couple = person("H", "Ivo /Melro/", "M", "BIRT BEF 1760", "DEAT AFT 1690"), person("W", "Rosa /Papoila/", "F", "BIRT BEF 1760", "DEAT AFT 1690")
            records = gedcom(*couple, person("A", "Gil /Melro/", "M", f"BAPM {raw}", "DEAT 1790"), family("F", "H", "W", "A")).decode()
            for finding in tc.check_tree(records.encode(), today=TODAY, only=["loose-limit"])["findings"]:
                written = re.search(r"write ((?:BEF|AFT) [^.]+)\.", finding["message"])[1]
                value, birth = gm.parse_date(written), "the birth" in finding["message"]
                rule = gm.years_earlier(day, 14 if finding["records"][0] == "@H@" else 13) if birth else day - 366 - (300 if finding["records"][0] == "@H@" else 0)
                with self.subTest(raw=raw, written=written):
                    self.assertTrue(value.high >= rule if birth else value.low <= rule, "the true day stays inside")
                    self.assertLess(abs((value.high if birth else value.low) - rule), tr.LOOSE_LIMIT_DAYS, "the same advice would come again")

    def test_from_two_years_on(self) -> None:
        for written, loose in (("BEF 4 JUN 1732", False), ("BEF 5 JUN 1732", True)):
            with self.subTest(written):
                self.assertEqual(bool(self.limits(person("H", "Ivo /Melro/", "M", f"BIRT {written}", "BAPM 5 JUN 1730", "DEAT 1790"))), loose)
        for written, loose in (("AFT 5 JUN 1728", False), ("AFT 4 JUN 1728", True)):
            with self.subTest(written):
                self.assertEqual(bool(self.limits(person("H", "Ivo /Melro/", "M", "BIRT 1700", "CENS 5 JUN 1730", f"DEAT {written}"))), loose)

    def test_every_wedding_counts_and_a_range_from_its_last_day(self) -> None:
        wife, men = person("W", "Rosa /Papoila/", "F", "BIRT BEF 1700", "DEAT 1741"), (person("H", "Ivo /Melro/", "M"), person("K", "Rui /Cotovia/", "M"))
        for dates, limit in ((("7 FEB 1695", "7 FEB 1673"), "BEF 1662"), (("7 FEB 1673", "7 FEB 1695"), "BEF 1662"), (("BET 1673 AND 1680",), "BEF 1669")):
            with self.subTest(dates=dates):
                said = self.limits(wife, *men, *(family(f"F{n}", who, "W", wedding=day) for n, (who, day) in enumerate(zip("HK", dates))))
                self.assertIn(limit, said["@W@ birth"])

    def test_when_the_limit_is_as_close_as_it_can_be(self) -> None:
        for father, mother, wedding in (
            (("BIRT 1700", "DEAT 1760"), ("BIRT ABT 1725", "DEAT ABT 1720"), "4 MAY 1725"),
            (("BIRT BEF 1712",), ("BIRT BEF 1714", "DEAT AFT 1724"), "4 MAY 1725"),
            (("BIRT BEF 1725",), ("DEAT AFT 1720",), "ABT 1725"),
            (("BIRT BEF 1725",), ("DEAT AFT 1720",), "31 FEB 1715"),
            (("BIRT BEF 1725",), ("DEAT AFT 1720",), "BET 1730 AND 1715"),
            (("BIRT BEF 1725",), ("DEAT AFT 1720",), "4 MAY 2725"),
            (("BIRT BET 1700 AND 1725",), ("DEAT BET 1700 AND 1760",), "4 MAY 1725"),
            (("BIRT BEF 1725", "BIRT 1702"), ("DEAT AFT 1700", "BURI 5 MAY 1760"), "4 MAY 1725"),
            (("BIRT BEF 1725", "BIRT BET 1700 AND 1720"), ("DEAT AFT 1720", "DEAT BET 1700 AND 1760"), "4 MAY 1725"),
        ):
            with self.subTest(father=father, mother=mother, wedding=wedding):
                self.assertEqual(self.parents(father, mother, wedding=wedding), {})

    def test_the_first_and_the_last_of_several(self) -> None:
        husbands = (person("H", "Anselmo /Ventoinha/", "M", "DEAT 1730"), person("G", "Ivo /Melro/", "M", "DEAT 1790"))
        wife = person("W", "Quitéria /Papoila/", "F", "BIRT BEF 1745", "DEAT AFT 1726")
        late = person("B", "Gil /Melro/", "M", "BIRT 7 AUG 1741", "BAPM 9 AUG 1741", "DEAT 1790")
        loose = self.limits(*husbands, wife, self.TOME, late, family("F", "H", "W", "A", wedding="4 MAY 1725"), family("F2", "G", "W", "B", wedding="2 FEB 1735"))
        self.assertIn("the wedding (4 MAY 1725)", loose["@W@ birth"])
        self.assertIn("the child @B@ Gil Melro (born 7 AUG 1741)", loose["@W@ death"])

    def test_a_foster_child_and_a_grown_up_who_was_baptized_prove_nothing(self) -> None:
        foster = person("A", "Tomé /Ventoinha/", "M", "BIRT 5 JUN 1730", "DEAT 1790", "+1 FAMC @F@", "+2 PEDI foster")
        self.assertEqual(self.parents(("DEAT 1760",), ("BIRT BEF 1725", "DEAT AFT 1720"), foster), {})
        self.assertEqual(self.parents(("DEAT 1760",), ("BIRT 1670", "DEAT AFT 1700"), person("A", "Tomé /Ventoinha/", "M", "BAPM 5 JUN 1730", "+2 AGE 30y", "DEAT 1790")), {})
        by_wedding = self.parents(("DEAT 1760",), ("BIRT BEF 1740", "BAPM 5 JUN 1730", "+2 AGE 34y", "DEAT 1760"), wedding="7 FEB 1735")
        self.assertIn("write BEF 1724.", by_wedding["@W@ birth"])
        by_child = self.parents(("DEAT 1760",), ("BIRT BEF 1700", "DEAT 1760"), person("B", "Gil /Ventoinha/", "M", "BIRT 1 JAN 1690", "DEAT 1760"), person("A", "Ivo /Ventoinha/", "M", "BAPM 5 JUN 1730", "+2 AGE 34y", "DEAT 1790"))
        self.assertIn("write BEF 1678.", by_child["@W@ birth"])
        groom = person("A", "Tomé /Ventoinha/", "M", "BAPM 5 JUN 1730", "DEAT 1790")
        bride = person("B", "Rosa /Melro/", "F", "BIRT 1700", "DEAT 1790")
        mother = person("W", "Quitéria /Papoila/", "F", "BIRT 1670", "DEAT AFT 1700")
        self.assertEqual(self.limits(mother, groom, bride, family("F", "", "W", "A"), family("F2", "A", "B", wedding="7 AUG 1735")), {}, "he married five years after this baptism")

    def test_two_dates_that_do_not_fit_into_one_life(self) -> None:
        for facts, wedding, text in (
            (("BIRT BEF 1725", "DEAT 3 MAY 1795"), "7 FEB 1673", "but the wedding (7 FEB 1673) would mean BEF 1660, and that doesn't fit the death (3 MAY 1795). One of the two belongs to somebody else, or has a wrong year."),
            (("BIRT BEF 6 JUN 1730", "BAPM 5 JUN 1730", "DEAT 1795"), "7 FEB 1740", "would mean BEF 1727, and that doesn't fit the baptism (5 JUN 1730)."),
            (("BIRT 1600", "DEAT AFT 1640"), "7 FEB 1725", "would mean AFT 6 FEB 1725, and that doesn't fit the birth (1600)."),
        ):
            with self.subTest(text):
                (message,) = self.parents(facts, ("DEAT 1790",), wedding=wedding, level="review").values()
                self.assertIn(text, message)
                self.assertNotIn("write", message)

    def test_advice_that_another_check_would_contradict(self) -> None:
        """Each limit is tried out on a copy of the tree before anybody is told to write it, also with --only."""
        wife = lambda *facts: person("W", "Rosa /Papoila/", "F", *facts)  # noqa: E731
        child = lambda *facts: person("C", "Tecla /Melro/", "F", *facts)  # noqa: E731
        man = lambda *facts: person("H", "Gil /Melro/", "M", *facts)  # noqa: E731
        for name, records, text in (
            ("older than her own mother", (person("M", "Ana /Cotovia/", "F", "BIRT 3 MAR 1720", "DEAT 1780"), wife("BIRT BEF 1760", "DEAT 1780"), child("BIRT 5 JUN 1700", "DEAT 1770"),
                                           family("G", "", "M", "W"), family("F", "", "W", "C")),
             "would mean BEF 1688. Then parent-age says: Age of the mother @M@ Ana Cotovia (born 3 MAR 1720) does not fit the only child: @W@ Rosa Papoila (born BEF 1688): mother not yet born. "
             "So one of these records belongs to somebody else, or has a wrong year. Don't change the limit before you know which."),
            ("a mother of ninety", (wife("BIRT 1650", "DEAT AFT 1690"), child("BIRT 5 JUN 1740", "DEAT 1795"), family("F", "", "W", "C")), "would mean AFT 4 JUN 1740. Then parent-age says: Age of the mother"),
            ("the widower had married again", (man("BIRT 1690", "DEAT 1760"), wife("BIRT 1695", "DEAT AFT 1720"), person("X", "Ines /Cotovia/", "F", "BIRT 1708", "DEAT 1770"), child("BIRT 5 JUN 1735", "DEAT 1795"),
                                               family("F", "H", "W", "C", wedding="3 MAY 1716"), family("G", "H", "X", wedding="8 MAY 1730")), "would mean AFT 4 JUN 1735. Then other-marriage says:"),
            ("the husband was dead at the wedding", (man("BIRT 1660", "DEAT 3 MAR 1710"), wife("BIRT 1670", "DEAT AFT 1700"), family("F", "H", "W", wedding="4 MAY 1745")),
             "would mean AFT 3 MAY 1745. Then event-order says: @H@ Gil Melro: marriage (4 MAY 1745) stands after the death (3 MAR 1710)."),
            ("the father was dead at the birth", (man("BIRT 1660", "DEAT 3 MAR 1710"), wife("BIRT 1690", "DEAT AFT 1700"), child("BIRT 5 JUN 1725", "DEAT 1795"), family("F", "H", "W", "C")),
             "would mean AFT 4 JUN 1725. Then born-after-parent-death says: The father @H@ Gil Melro"),
            ("the child came long before the wedding", (man("BIRT 1660", "DEAT 1760"), wife("BIRT BEF 1725", "DEAT 1760"), child("BIRT 5 JUN 1690", "DEAT 1770"), family("F", "H", "W", "C", wedding="4 MAY 1726")),
             "would mean BEF 1678. Then born-before-wedding says:"),
        ):
            with self.subTest(name):
                (message,) = self.limits(*records, level="review").values()
                self.assertIn(text, message)
                self.assertNotIn("write", message)

    def test_advice_from_a_wedding_that_does_not_fit_the_grandchildren(self) -> None:
        """A closer limit for her would only hide that the wedding of 1673 belongs to somebody else."""
        for born, level in (("1790", "advice"), ("1800", "review")):
            records = (
                person("W", "Rosa /Papoila/", "F", "BIRT BEF 1700", "DEAT 1760"), person("H", "Gil /Melro/", "M", "DEAT 1760"), person("S", "Ivo /Melro/", "M"),
                person("G", "Zita /Melro/", "F", f"BIRT {born}", "DEAT 1860"), family("F", "H", "W", "S", wedding="1673"), family("F2", "S", "", "G"))
            with self.subTest(born):
                (message,) = self.limits(*records, level=level).values()
                self.assertIn("If it is theirs, write BEF 1662." if level == "advice" else "would mean BEF 1662. Then undated-between says: These dates do not fit together: @G@ Zita Melro (born 1800)", message)

    def test_a_doubt_about_something_else_leaves_the_advice(self) -> None:
        """Her first child doesn't fit, but the limit of her death rests on her last child."""
        wife = person("W", "Rosa /Papoila/", "F", "BIRT 1695", "DEAT AFT 1720")
        children = person("B", "Ana /Melro/", "F", "BIRT 1704", "DEAT 1760"), person("C", "Tecla /Melro/", "F", "BIRT 5 JUN 1730", "DEAT 1795")
        records = (wife, *children, family("F", "", "W", "B"), family("G", "", "W", "C"))
        self.assertIn("parent-age", found(check(*records)))
        self.assertIn("If it is theirs, write AFT 4 JUN 1730.", self.limits(*records)["@W@ death"])

    def test_a_birthday_that_may_be_a_copy_gives_no_exact_limit(self) -> None:
        """Baptized on 5 June, perhaps born on the 1st: the mother may have died on the 3rd."""
        same_day = person("A", "Tomé /Ventoinha/", "M", "BIRT 5 JUN 1730", "BAPM 5 JUN 1730", "DEAT 1790")
        proven = f"{same_day}\n1 NOTE Born and baptized the same day."
        for child, text in ((same_day, "the child @A@ Tomé Ventoinha (baptized 5 JUN 1730) gives a closer limit. If it is theirs, write AFT 1728."), (proven, "(born 5 JUN 1730) gives a closer limit. If it is theirs, write AFT 4 JUN 1730.")):
            with self.subTest(text):
                self.assertIn(text, self.parents(("DEAT 1760",), ("BIRT 1700", "DEAT AFT 1720"), child)["@W@ death"])

    def test_no_limit_from_a_birth_and_a_baptism_that_do_not_fit(self) -> None:
        """BEF 1700 and a baptism of 1740: one of the two is wrong, so the child says nothing about its mother. She may have died in 1695."""
        for tag, limit in (("DEAT", "DEAT AFT 1690"), ("BIRT", "BIRT BEF 1735")):
            other = "BIRT 1670" if tag == "DEAT" else "DEAT 1760"
            for baptism, expected in (("5 JUN 1740", 0), ("5 JUN 1700", 1)):
                with self.subTest(limit, baptism=baptism):
                    report = check(person("W", "Rosa /Papoila/", "F", limit, other), person("A", "Tecla /Melro/", "F", "BIRT BEF 1700", f"BAPM {baptism}", "DEAT 1795"), family("F", "", "W", "A"))
                    self.assertEqual(sum(f["records"][0] == "@W@" for f in report["findings"] if f["test"] == "loose-limit"), expected)

    def test_a_limit_that_would_contradict_the_own_baptism_is_no_advice(self) -> None:
        """The advice was "write BEF 1731". Then nothing in the report spoke of the child of 1743 any more."""
        mother = ("Rosa /Papoila/", "F", "BAPM ABT 1744", "DEAT 1799")
        child = (person("A", "Tecla /Melro/", "F", "BIRT 11 APR 1743", "DEAT 1795"), family("F", "", "W", "A"))
        message = self.limits(person("W", *mother, "BIRT BEF 1790"), *child, level="review")["@W@ birth"]
        self.assertIn("would mean BEF 1731. Then late-baptism says: @W@ Rosa Papoila was baptized at least 2 years after the birth", message)
        self.assertIn("late-baptism", found(check(person("W", *mother, "BIRT BEF 1731"), *child)))

    def test_begin_with_the_child(self) -> None:
        loose = self.limits(
            person("W", "Quitéria /Papoila/", "F", "BIRT BEF 1700", "DEAT 1710"), person("A", "Tecla /Ventoinha/", "F", "BIRT BEF 1700", "DEAT 1740"), person("G", "Ivo /Melro/", "M", "DEAT 1740"),
            family("F", "", "W", "A"), family("F2", "G", "A", wedding="5 MAY 1673"))
        self.assertIn("write BEF 1662.", loose["@A@ birth"])
        self.assertIn("gives a closer limit, at least BEF 1688. Begin with the child: its own limit is too loose as well.", loose["@W@ birth"])

    def test_a_limit_before_the_first_year(self) -> None:
        couple = (person("H", "Anselmo /Ventoinha/", "M", "BIRT BEF 0040", "DEAT 0060"), person("W", "Quitéria /Papoila/", "F", "DEAT 0061"))
        self.assertEqual(list(self.limits(*couple, family("F", "H", "W", wedding="4 MAY 0009"))), ["@H@ birth"])

    def test_no_limit_gives_away_a_date_of_somebody_who_may_be_living(self) -> None:
        man = person("H", "Anselmo /Ventoinha/", "M", "BIRT BEF 1965", "DEAT AFT 1972", "+2 PLAC Vila Nova")
        for name, records in {
            "a child": (person("A", "Tomé /Ventoinha/", "M", "BIRT 5 JUN 1977"), family("F", "H", "", "A")),
            "a wife": (person("W", "Quitéria /Papoila/", "F", "BIRT 1950"), family("F", "H", "W", wedding="4 MAY 1977")),
            "a wife without any date": (person("W", "Quitéria /Papoila/", "F"), family("F", "H", "W", wedding="4 MAY 1977")),
            "the person": (person("W", "Quitéria /Papoila/", "F", "BIRT BEF 1990", "BAPM 5 JUN 1977"),),
        }.items():
            with self.subTest(name):
                report = check(man, *records)
                self.assertNotIn("1977", json.dumps(report))
                self.assertNotIn("loose-limit", found(report))
        dead = check(man, person("W", "Quitéria /Papoila/", "F", "BIRT 1950", "DEAT 1999", "+2 PLAC Vila Nova"), family("F", "H", "W", wedding="4 MAY 1977"))
        self.assertIn("loose-limit", found(dead), "nobody in this couple can be living")


class FamilyRuleTests(unittest.TestCase):
    def parents(self, child_birth: str, **born) -> dict:
        return check(
            person("H", "Anselmo /Ventoinha/", "M", f"BIRT {born.get('father', '1700')}", "DEAT 1799"),
            person("W", "Quitéria /Papoila/", "F", f"BIRT {born.get('mother', '1700')}", "DEAT 1799"),
            person("A", "Tomé /Ventoinha/", "M", f"BIRT {child_birth}", "DEAT 1799"), family("F", "H", "W", "A"),
        )

    def test_age_of_the_parents(self) -> None:
        self.assertEqual(found(self.parents("1 JUN 1725"), "error", "review"), set())
        for level, options in (
            ("error", {"mother": "1 JAN 1714"}), ("error", {"father": "1 JAN 1712"}), ("error", {"mother": "1 JAN 1660"}),
            ("review", {"mother": "1 JAN 1674"}), ("error", {"father": "1 JAN 1630"}), ("review", {"mother": "ABT 1735"}),
            ("review", {"mother": "1 JAN 1711"}), ("review", {"father": "1 JAN 1710"}), ("review", {"father": "1 JAN 1652"}),
        ):
            with self.subTest(options=options):
                self.assertEqual(one(self.parents("1 JUN 1725", **options), "parent-age")["level"], level)

    def test_one_wrong_parent_gives_one_finding_for_all_children(self) -> None:
        children = [person(f"C{i}", f"{n} /Ventoinha/", "F", f"BIRT {1650 + 3 * i}", "DEAT 1700") for i, n in enumerate(("Rosa", "Tecla", "Úrsula"))]
        report = household(*children, wedding="")
        mothers = [f for f in report["findings"] if f["test"] == "parent-age" and "mother" in f["message"]]
        self.assertEqual(len(mothers), 1)
        self.assertIn("3 of 3 children", mothers[0]["message"])

    def test_births_after_a_parents_death(self) -> None:
        def born(day: str, father: str = "1 JAN 1730", mother: str = "1790") -> dict:
            return check(
                person("H", "Anselmo /Ventoinha/", "M", "BIRT 1700", f"DEAT {father}"),
                person("W", "Quitéria /Papoila/", "F", "BIRT 1705", f"DEAT {mother}"),
                person("A", "Tomé /Ventoinha/", "M", f"BIRT {day}", "DEAT 1790"), family("F", "H", "W", "A"),
            )
        self.assertNotIn("born-after-parent-death", found(born("20 OCT 1730")))
        self.assertEqual(one(born("20 NOV 1730"), "born-after-parent-death")["level"], "error")
        self.assertNotIn("born-after-parent-death", found(born("5 MAY 1729", mother="5 MAY 1729")))
        self.assertIn("born-after-parent-death", found(born("6 MAY 1729", mother="5 MAY 1729")))
        baptised_later = check(
            person("W", "Quitéria /Papoila/", "F", "BIRT 1705", "DEAT 5 MAY 1729"),
            person("A", "Tomé /Ventoinha/", "M", "BAPM 12 MAY 1729", "DEAT 1790"), family("F", "", "W", "A"),
        )
        self.assertNotIn("born-after-parent-death", found(baptised_later))

    def test_births_too_close(self) -> None:
        def second(day: str) -> dict:
            return household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1730", "DEAT 1790"), person("B", "Rosa /Ventoinha/", "F", f"BIRT {day}", "DEAT 1791"))
        self.assertEqual(one(second("1 NOV 1730"), "births-too-close")["level"], "error")
        self.assertEqual(one(second("10 FEB 1731"), "births-too-close")["level"], "review")
        for day in ("2 JUN 1730", "1 JUN 1731", "1730", "ABT NOV 1730"):
            with self.subTest(day=day):
                self.assertNotIn("births-too-close", found(second(day)))

    def test_births_over_too_many_years(self) -> None:
        def last(day: str) -> dict:
            return household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1790"), person("B", "Rosa /Ventoinha/", "F", f"BIRT {day}", "DEAT 1791"))
        self.assertEqual(one(last("2 JUN 1766"), "births-too-far-apart")["level"], "error")
        self.assertEqual(one(last("1 AUG 1757"), "births-too-far-apart")["level"], "review")  # from 13 to 52 years a mother has 39
        for born, rare in (("2 JUN 1766", False), ("1 AUG 1757", True), ("ABT 1810", False)):
            self.assertEqual("That is very rare." in one(last(born), "births-too-far-apart")["message"], rare, born)
        self.assertEqual(one(last("1 AUG 1754"), "births-too-far-apart")["level"], "review")
        self.assertNotIn("births-too-far-apart", found(last("1 AUG 1750")))
        limits = household(person("A", "Rosa /Ventoinha/", "F", "BIRT BEF 1726", "DEAT 1790"), person("B", "Luzia /Ventoinha/", "F", "BAPM 4 MAR 1758", "DEAT 1791"))
        self.assertIn("born over at least 30 years: @A@ Rosa Ventoinha (born BEF 1726) to @B@ Luzia Ventoinha (baptized 4 MAR 1758)", one(limits, "births-too-far-apart")["message"])
        self.assertEqual(one(last("1 AUG 1757"), "born-long-after-wedding")["level"], "review")
        self.assertNotIn("born-long-after-wedding", found(last("1 AUG 1754")))
        two_wives = check(
            *COUPLE, person("V", "Zita /Cotovia/", "F", "BIRT 1725", "DEAT 1790"), person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1790"),
            person("B", "Rosa /Ventoinha/", "F", "BIRT 1 AUG 1757", "DEAT 1791"), family("F", "H", "W", "A"), family("G", "H", "V", "B"),
        )
        self.assertNotIn("births-too-far-apart", found(two_wives))
        for first, second, level, score in (("1 JUN 1726", "2 JUN 1766", "error", 87), ("1 JUN 1726", "1 AUG 1757", "review", 70), ("ABT 1726", "2 JUN 1779", "review", 55), ("1 JUN 1726", "ABT 1779", "review", 55)):
            item = one(household(person("A", "Tomé /Ventoinha/", "M", f"BIRT {first}", "DEAT 1790"), person("B", "Rosa /Ventoinha/", "F", f"BIRT {second}", "DEAT 1791")), "births-too-far-apart")
            with self.subTest(first=first, second=second):
                self.assertEqual((item["level"], item["score"]), (level, score), "a date that is only about right is no error")

    def test_the_widest_distance_from_the_wedding_is_named(self) -> None:
        def children(*days: str) -> dict:
            return household(*(person(f"A{n}", name, "M", f"BIRT {day}", "DEAT 1799") for n, (name, day) in enumerate(zip(("Tomé /Ventoinha/", "Gil /Ventoinha/"), days))))
        self.assertIn("2 of 2 children came up to 5 years earlier", one(children("1 JUN 1719", "1 JUN 1722"), "born-before-wedding")["message"])
        self.assertIn("2 of 2 children came up to 35 years later", one(children("1 JUN 1757", "1 JUN 1760"), "born-long-after-wedding")["message"])

    def test_births_before_the_wedding(self) -> None:
        def born(day: str) -> dict:
            return household(person("A", "Tomé /Ventoinha/", "M", f"BIRT {day}", "DEAT 1790"))
        self.assertEqual(one(born("1 JUN 1721"), "born-before-wedding")["level"], "review")
        self.assertEqual(one(born("1 JUN 1723"), "born-before-wedding")["level"], "advice")
        self.assertNotIn("born-before-wedding", found(born("1 FEB 1725")))

    def test_age_at_the_wedding(self) -> None:
        def bride(born: str) -> dict:
            wife = person("W", "Quitéria /Papoila/", "F", f"BIRT {born}", "DEAT 2 OCT 1775")
            return check(COUPLE[0], wife, family("F", "H", "W", wedding="4 MAY 1725"))
        for born, level in (("8 MAR 1716", "error"), ("8 MAR 1713", "review"), ("8 MAR 1711", "advice"), ("ABT 1722", "review")):
            with self.subTest(born=born):
                item = one(bride(born), "marriage-age")
                self.assertEqual((item["level"], item["records"]), (level, ["@W@", "@F@"]))
        self.assertNotIn("marriage-age", found(bride("8 MAR 1708")))

    def test_length_of_life(self) -> None:
        self.assertEqual(one(household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1730", "DEAT 1840")), "lifespan")["level"], "error")

    def test_a_wedding_or_a_census_long_after_the_birth_is_a_namesake(self) -> None:
        groom = person("H", "Tomé /Ventoinha/", "M", "BIRT 8 JAN 1764")
        finding = one(check(groom, family("F", "H", "", wedding="17 FEB 1877")), "lifespan")
        self.assertEqual((finding["level"], finding["records"]), ("error", ["@H@"]))
        self.assertIn("marriage 17 FEB 1877", finding["message"])
        bride = person("W", "Lia /Papoila/", "F", "BIRT 1940")
        hidden = one(check(person("H", "Tomé /Ventoinha/", "M", "BIRT 1850", "CENS 1870"), bride, family("F", "H", "W", wedding="17 FEB 1960")), "lifespan")["message"]
        self.assertEqual(hidden, "@H@ Tomé Ventoinha would have lived too many years: born 1850, marriage (date hidden).")
        self.assertIn("lifespan", found(check(person("A", "Ivo /Melro/", "M", "BIRT 1764", "CENS 1801", "CENS 1890"))))
        self.assertNotIn("lifespan", found(check(person("A", "Ivo /Melro/", "M", "BIRT 1764", "CENS 1801"))))
        self.assertNotIn("lifespan", found(check(person("A", "Ivo /Melro/", "M", "BIRT 1764", "PROB 1890"))))

    def test_a_vague_birth_does_not_hide_what_the_baptism_says(self) -> None:
        """"About 1571" makes a mother of 1585 possible. Her baptism of 1575 does not."""
        def told(*records: str) -> dict[str, str]:
            return {f["test"]: f["message"] for f in check(*records)["findings"]}

        def mother_and_child(mother: list[str], child: list[str]) -> dict[str, str]:
            return told(person("M", "Rosa /Papoila/", "F", *mother, "DEAT 1664"), person("C", "Gil /Melro/", "M", *child), family("F", "", "M", "C"))

        young, known = mother_and_child(["BIRT ABT 1571", "BAPM 6 AUG 1575"], ["BIRT 29 JUL 1585"]), mother_and_child(["BAPM 6 AUG 1575"], ["BIRT 29 JUL 1585"])
        self.assertIn("@M@ Rosa Papoila (baptized 6 AUG 1575), mother of @C@ Gil Melro (born 29 JUL 1585)", young["undated-between"])
        self.assertNotIn("parent-age", young)
        self.assertNotIn("undated-between", known)  # once is enough
        self.assertIn("parent-age", known)
        old = mother_and_child(["BIRT 31 DEC 1585"], ["BIRT BEF 1646", "BAPM AFT 1644"])
        self.assertIn("@C@ Gil Melro (baptized AFT 1644), child of @M@ Rosa Papoila (born 31 DEC 1585)", old["undated-between"])
        self.assertNotIn("undated-between", mother_and_child(["BIRT 31 DEC 1595"], ["BIRT BEF 1646", "BAPM AFT 1644"]))
        on_hold = mother_and_child(["BIRT 21 JAN 1561"], ["BIRT\n2 _DISPUTED_DATE 1642", "DEAT 12 DEC 1723"])
        self.assertIn("@C@ Gil Melro (died 12 DEC 1723), child of @M@ Rosa Papoila (born 21 JAN 1561)", on_hold["undated-between"])
        late = mother_and_child(["DEAT 1640"], ["BIRT BEF 1646", "BAPM AFT 1644"])
        self.assertIn("child of @M@ Rosa Papoila (died 1640)", late["undated-between"])
        married = told(person("M", "Rosa /Papoila/", "F", "BIRT AFT 1694", "BAPM 18 DEC 1794", "DEAT 1799"), family("F", "", "M", wedding="19 APR 1725"))
        self.assertIn("marriage (19 APR 1725) stands before the baptism (18 DEC 1794)", married["event-order"])
        gone = told(person("M", "Gil /Melro/", "M", "BIRT ABT 1585", "CENS 22 APR 1581", "BURI 30 AUG 1698"))
        self.assertIn("census 22 APR 1581, buried 30 AUG 1698", gone["lifespan"])

    def test_a_wedding_shows_the_age_where_no_birth_is_known(self) -> None:
        """A man of a list of weddings who married in 1835 and "died in 1959": one century is wrong. A bride is at least 12 years old, a groom 14."""
        def told(sex: str, wedding: str, *life: str) -> str:
            report = check(person("H", "Ivo /Melro/", sex, *life), family("F", *(("H", "") if sex == "M" else ("", "H")), wedding=wedding), only=["lifespan"])
            return " ".join(f"{f['level']}: {f['message']}" for f in report["findings"])

        self.assertEqual(told("M", "3 MAY 1835", "DEAT 20 DEC 1909"), "")
        self.assertEqual(told("M", "3 MAY 1835", "DEAT 20 DEC 1959"), "error: @H@ Ivo Melro would have lived at least 138 years: marriage 3 MAY 1835, died 20 DEC 1959.")
        for sex, last, silent in (("M", "1 MAY 1926", True), ("M", "4 JUN 1926", False), ("F", "1 MAY 1928", True), ("F", "4 JUN 1928", False)):
            self.assertEqual(told(sex, "3 MAY 1835", f"DEAT {last}") == "", silent, (sex, last))
        self.assertTrue(told("M", "ABT 1790", "DEAT 1959").startswith("review"))
        self.assertIn("residence 1780, census 1890", told("F", "", "RESI 1780", "CENS 1890"))
        self.assertEqual(told("F", "", "RESI 1780", "CENS 1880"), "")
        self.assertEqual(told("M", "AFT 1700", "DEAT 1900"), "")
        self.assertIn("138 years: marriage 3 MAY 1835, died", told("M", "3 MAY 1835", "BIRT BEF 1880", "DEAT 20 DEC 1959"))
        self.assertIn("138 years: marriage 3 MAY 1835, died", told("M", "3 MAY 1835", "BIRT AFT 1750", "DEAT 20 DEC 1959"))
        for death in ("AFT 1760", "BEF 1960"):
            self.assertIn("189 years: born 1700, census 1890.", told("M", "", "BIRT 1700", f"DEAT {death}", "CENS 1890"))
        self.assertIn("born BEF 1781, died", told("M", "3 MAY 1799", "BIRT BEF 1781", "DEAT 20 DEC 1959"))
        self.assertEqual(told("M", "3 MAY 1835", "BIRT 1880", "DEAT 20 DEC 1959"), "")  # event-order tells that
        both = check(person("H", "Ivo /Melro/", "M"), family("F1", "H", "", wedding="1652"), family("F2", "H", "", wedding="1760"), only=["lifespan"])["findings"]
        self.assertIn("marriage 1652, marriage 1760", both[0]["message"])

    def test_the_wedding_of_somebody_who_may_be_living_stays_hidden(self) -> None:
        records = (person("H", "Ivo /Melro/", "M", "DEAT 1999"), person("W", "Lia /Papoila/", "F", "BIRT 1950"), family("F", "H", "W", wedding="17 FEB 1870"))
        (finding,) = check(*records, only=["lifespan"])["findings"]
        self.assertEqual(finding["message"], "@H@ Ivo Melro would have lived too many years: marriage (date hidden), died 1999.")

    def test_adopted_and_step_children_are_not_births(self) -> None:
        for note in ("+1 FAMC @F@\n2 PEDI adopted", "+1 FAMC @F@\n2 PEDI foster"):
            report = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1706", "DEAT 1790", note), wedding="")
            self.assertNotIn("parent-age", found(report))

    def test_a_link_written_on_one_side_only_is_still_tested(self) -> None:
        report = check(COUPLE[1], person("A", "Tomé /Ventoinha/", "M", "BIRT 1709", "DEAT 1790", "+1 FAMC @F@"), family("F", "", "W"))
        self.assertIn("parent-age", found(report))


class UndatedBetweenTests(unittest.TestCase):
    """Two dates contradict each other. The people between them have no date, so no other test sees it."""

    def told(self, *records: str, level: str = "error") -> str:
        report = check(*records, only=["undated-between"])
        self.assertEqual({f["level"] for f in report["findings"]} - {level}, set())
        self.assertLessEqual(len(report["findings"]), 1)
        return "".join(f["message"] for f in report["findings"])

    def records(self, *lives: tuple[str, ...], sexes: str = "FMF", wedding: str = "", partner: str = "DEAT 1800") -> list[str]:
        """A parent, a child, a grandchild. `wedding` is that of the last one."""
        names, last = ("Rosa /Papoila/", "Gil /Melro/", "Zita /Melro/"), len(lives) - 1
        out = [person(f"P{n}", names[n], sexes[n], *life) for n, life in enumerate(lives)]
        out += [family(f"F{n}", f"P{n}" * (sexes[n] == "M"), f"P{n}" * (sexes[n] == "F"), f"P{n + 1}") for n in range(last)]
        if wedding:
            couple = (f"P{last}", "X") if sexes[last] == "M" else ("X", f"P{last}")
            out += [person("X", "Ivo /Cotovia/", "F" if sexes[last] == "M" else "M", *([partner] if partner else [])), family("FX", *couple, wedding=wedding)]
        return out

    def line(self, *lives: tuple[str, ...], level: str = "error", **facts) -> str:
        return self.told(*self.records(*lives, **facts), level=level)

    def test_a_grandchild_born_too_early(self) -> None:
        """A mother is at least 13 years old, a father 14."""
        self.assertEqual(
            self.line(("BIRT 5 JUL 1847",), (), ("BIRT 4 JUL 1874",)),
            "These dates do not fit together: @P0@ Rosa Papoila (born 5 JUL 1847), mother of @P1@ Gil Melro (no date), father of @P2@ Zita Melro (born 4 JUL 1874). "
            "By the first date the last one was born in 1874 at the earliest. One date or one link is wrong.")
        self.assertEqual(self.line(("BIRT 5 JUL 1847",), (), ("BIRT 5 JUL 1874",)), "")

    def test_somebody_who_died_as_a_parent_was_grown_up(self) -> None:
        """The son of a man born in 1697 died in 1719 and had a daughter. So he was born by 1706, when his father was eight."""
        def told(last: str, sex: str, death: str) -> str:
            return self.line(("BIRT 4 MAY 1697",), (f"DEAT {death}",), (last,), sexes="M" + sex + "F")

        self.assertEqual(
            told("DEAT 3 MAY 1790", "M", "13 NOV 1719"),
            "These dates do not fit together: @P0@ Rosa Papoila (born 4 MAY 1697), father of @P1@ Gil Melro (died 13 NOV 1719 as a father). "
            "By the first date the last one was born in 1711 at the earliest. One date or one link is wrong.")
        self.assertEqual(told("DEAT 3 MAY 1790", "M", "4 MAY 1725"), "")  # fourteen and fourteen, and a son born 300 days later
        self.assertIn("as a mother", told("DEAT 3 MAY 1790", "F", "3 MAY 1724"))
        self.assertEqual(told("DEAT 3 MAY 1790", "F", "4 MAY 1724"), "")
        groom = [person("F", "Rui /Melro/", "M", "BIRT 4 MAY 1697"), person("G", "Gil /Melro/", "M", "DEAT 13 NOV 1719"), person("W", "Ana /Gaio/", "F"), family("F1", "F", "", "G"), family("F2", "G", "W")]
        self.assertIn("(died 13 NOV 1719 as a husband)", self.told(*groom))

    def test_a_grandparent_who_died_too_early(self) -> None:
        """A father is at most 80 years old, a mother 52, and nobody is born after the death of the mother."""
        self.assertIn(
            "@P2@ Zita Melro (born 1 JAN 1900), child of @P1@ Gil Melro (no date), child of @P0@ Rosa Papoila (died 1819). "
            "By the first date @P1@ Gil Melro was born in 1820 at the earliest. The parent was dead by then. One date or one link is wrong.",
            self.line(("DEAT 1819",), (), ("BIRT 1 JAN 1900",)))
        self.assertEqual(self.line(("DEAT 1820",), (), ("BIRT 1 JAN 1900",)), "")
        self.assertIn("child of @P0@ Rosa Papoila (born 1767). By the first date the last one was born in 1768 at the earliest.", self.line(("BIRT 1767",), (), ("BIRT 1 JAN 1900",)))
        self.assertEqual(self.line(("BIRT 1768",), (), ("BIRT 1 JAN 1900",)), "")

    def test_a_child_born_after_the_death_of_a_parent(self) -> None:
        """Nobody knows when the child was born, but the child died in 1790, so not before 1685. A father can die 300 days earlier."""
        child = ("DEAT 1 JAN 1790",)
        for sex, wrong, right in (("F", "31 DEC 1684", "1 JAN 1685"), ("M", "6 MAR 1684", "7 MAR 1684")):
            self.assertIn(
                f"@P1@ Gil Melro (died 1 JAN 1790), child of @P0@ Rosa Papoila (died {wrong}). By the first date @P1@ Gil Melro was born in 1685 at the earliest. The parent was dead by then.",
                self.line((f"DEAT {wrong}",), child, sexes=sex + "M"))
            self.assertEqual(self.line((f"DEAT {right}",), child, sexes=sex + "M"), "")
        self.assertIn("(buried 1684)", self.line(("BURI 1684",), child))
        self.assertEqual(self.told(*self.records(("DEAT 1700",), ("BIRT 1750",))), "")  # born-after-parent-death tells that
        self.assertIn("born-after-parent-death", found(check(*self.records(("DEAT 1700",), ("BIRT 1750", "DEAT 1790")))))

    def couple(self, man: str, woman: str, wedding: str = "", *more: str) -> list[str]:
        return [person("M", "Gil /Melro/", "M", *filter(None, [man])), person("W", "Ana /Gaio/", "F", *filter(None, [woman])), family("F", "M", "W", wedding=wedding), *more]

    def test_a_couple_that_can_never_have_met(self) -> None:
        """No wedding date, so no other test compares the two. The wife was at least 12 at the wedding, the husband 14."""
        self.assertEqual(
            self.told(*self.couple("DEAT 1700", "BIRT 1750")),
            "These dates do not fit together: @W@ Ana Gaio (born 1750), wife of @M@ Gil Melro (died 1700). By the first date @W@ Ana Gaio was born in 1750 at the earliest. "
            "That is too late for this marriage. One date or one link is wrong.")
        for (man, woman), fits in ((("DEAT 1761", "BIRT 1750"), False), (("DEAT 1762", "BIRT 1750"), True), (("BIRT 1750", "DEAT 1763"), False), (("BIRT 1750", "DEAT 1764"), True)):
            self.assertEqual(self.told(*self.couple(man, woman)) == "", fits, (man, woman))
        self.assertIn("wife of @M@ Gil Melro (died 1700). By the first date @W@ Ana Gaio was born in 1748 at the earliest.", self.told(
            *self.couple("DEAT 1700", ""), person("C", "Ivo /Cotovia/", "M", "BIRT 1800"), family("F2", "", "W", "C")))

    def test_a_couple_born_more_than_80_years_apart(self) -> None:
        self.assertIn(
            "@W@ Ana Gaio (born 1 JAN 1781), wife of @M@ Gil Melro (born 1700). By the first date the last one was born in 1701 at the earliest. One date or one link is wrong.",
            self.told(*self.couple("BIRT 1700", "BIRT 1 JAN 1781")))
        self.assertEqual(self.told(*self.couple("BIRT 1700", "BIRT 1 JAN 1780")), "")

    def test_a_couple_with_a_dated_wedding_is_left_to_the_other_tests(self) -> None:
        dead = self.couple("DEAT 1700", "BIRT 1750", "1770")
        self.assertEqual(self.told(*dead), "")
        self.assertIn("event-order", found(check(*dead)))
        for unsure in ("ABT 1770", "(soon after Easter)"):
            self.assertNotEqual(self.told(*self.couple("DEAT 1700", "BIRT 1750", unsure)), "", unsure)

    def test_a_death_or_a_wedding_is_a_date_too(self) -> None:
        """Nobody lives longer than 105 years, a bride is at least 12 years old and a groom 14."""
        self.assertIn(
            "(died 13 JAN 1994), father of @P1@ Gil Melro (born 12 JAN 1903). By the first date the last one was born in 1903 at the earliest.",
            self.line(("DEAT 13 JAN 1994",), ("BIRT 12 JAN 1903", "DEAT 1960"), sexes="MM"))
        self.assertEqual(self.line(("DEAT 13 JAN 1994",), ("BIRT 13 JAN 1903", "DEAT 1960"), sexes="MM"), "")
        for sex, wrong, right in (("F", "17 AUG 1769", "18 AUG 1769"), ("M", "17 AUG 1771", "18 AUG 1771")):
            parent = ("BIRT 18 AUG 1743",)
            self.assertIn(
                f"(born 18 AUG 1743), father of @P1@ Gil Melro (married {wrong}). By the first date the last one was born in 1757 at the earliest.", self.line(parent, (), sexes="M" + sex, wedding=wrong))
            self.assertEqual(self.line(parent, (), sexes="M" + sex, wedding=right), "")

    def test_the_family_of_the_wedding_is_named(self) -> None:
        (finding,) = check(*self.records(("BIRT 1743",), (), sexes="MF", wedding="1751"), only=["undated-between"])["findings"]
        self.assertEqual(finding["records"], ["@P0@", "@P1@", "@F0@", "@FX@"])

    def test_a_life_that_goes_on_too_long_shows_the_latest_birth(self) -> None:
        """Born after 1600 and dead in 1994 is no contradiction by itself. With a child of 1703 it is."""
        parent = ("BIRT AFT 1600", "DEAT 1994")
        self.assertIn("(died 1994), father of @P1@ Gil Melro (born 1703)", self.line(parent, ("BIRT 1703", "DEAT 1760"), sexes="MM"))
        self.assertIn("(residence 1901), mother of @P1@ Gil Melro (born 1703)", self.line(("RESI 1901",), ("BIRT 1703", "DEAT 1760")))

    def test_what_other_tests_compare_is_not_told_twice(self) -> None:
        for name, records in (
            ("parent-age", self.records(("BIRT 1850",), ("BIRT 1840",))),
            ("births-too-far-apart", [*self.records((), ("BIRT 1700",)), person("B", "Tecla /Melro/", "F", "BAPM 1790"), family("F9", "", "P0", "B")]),
        ):
            self.assertEqual(self.told(*records), "")
            self.assertIn(name, found(check(*records)))
        by_father = [*self.records((), ("BIRT 1700",), sexes="MM"), family("F9", "P0", "", "B")]
        born = lambda year: person("B", "Tecla /Melro/", "F", f"BIRT {year}")  # noqa: E731
        self.assertIn("@B@ Tecla Melro (born 1767), child of @P0@ Rosa Papoila (no date), father of @P1@ Gil Melro (born 1700)", self.told(*by_father, born(1767)))
        self.assertEqual(self.told(*by_father, born(1766)), "")

    def test_what_is_not_sure_proves_nothing(self) -> None:
        old, young = ("BIRT 1847",), ("BIRT 1850",)
        self.assertNotEqual(self.line(old, (), young), "")
        for life in ("BIRT ABT 1847", "BIRT EST 1847", "BIRT CAL 1847", "BIRT (1847)", "BIRT 2184"):
            self.assertEqual(self.line((life,), (), young), "", life)
        self.assertEqual(self.line(old, (), ("BIRT ABT 1850",)), "")
        self.assertEqual(self.line(("+1 BIRT", "+2 _DISPUTED_DATE 1847"), (), young), "")
        self.assertEqual(self.line(("DEAT 1700", "BURI 1990"), (), ("BIRT 1715", "DEAT 1760")), "")  # the grave was moved
        self.assertEqual(self.line(("DEAT 1700", "BURI 1790"), ("BIRT 1695",)), "")
        self.assertIn("(buried 1790), mother of @P1@ Gil Melro (born 1695)", self.line(("BURI 1790",), ("BIRT 1695",)))
        self.assertIn("(buried 1990)", self.line(("BURI 1990",), (), ("BIRT 1715", "DEAT 1760")))
        self.assertEqual(self.line(("DEAT ABT 1750", "BURI 1900"), ("BIRT 1730", "DEAT 1790")), "")  # that grave as well
        self.assertIn("mother of @P1@ Gil Melro (no sure date), father of", self.line(old, ("BIRT ABT 1849",), young))

    def test_a_burial_can_be_a_month_after_the_death(self) -> None:
        """Dead at the end of the 105th year, and buried in the next month."""
        self.assertEqual(self.line(("BURI 31 JAN 1790",), ("BIRT 31 DEC 1697",)), "")
        self.assertIn("(buried 31 JAN 1790), mother of @P1@", self.line(("BURI 31 JAN 1790",), ("BIRT 30 DEC 1697",)))

    def test_a_life_with_contradictions_of_its_own_is_left_to_the_other_tests(self) -> None:
        for life in (("BIRT 1600", "DEAT 1847"), ("BIRT 1847", "DEAT 1800")):
            self.assertEqual(self.line(life, (), ("BIRT 1700",)), "")
            self.assertEqual(self.line(("BIRT 1900",), life), "")

    def test_a_baptism_asks_and_that_of_an_adult_says_little(self) -> None:
        """A date of baptism can be that of a grown person, so the finding asks."""
        message = self.line(("BAPM 3 MAY 1847",), (), ("BIRT 1850",), level="review")
        self.assertIn("(baptized 3 MAY 1847), mother of", message)
        self.assertIn("the last one was born in 1873 at the earliest", message)
        self.assertEqual(self.line(("BAPM 3 MAY 1847", "+1 NOTE Baptized as an adult."), (), ("BIRT 1850",)), "")

    def test_only_children_by_birth_count(self) -> None:
        for kind, expected in (("adopted", False), ("foster", False), ("birth", True)):
            young = ("BIRT 1850", "+1 FAMC @F1@", f"+2 PEDI {kind}")
            self.assertEqual(bool(self.line(("BIRT 1847",), (), young)), expected, kind)

    def test_one_wrong_link_is_told_once(self) -> None:
        """One man who died in 1994 has children from 1703 on."""
        def father_of(number: int) -> str:
            children = [person(f"C{n}", "Ana /Melro/", "F", f"BIRT {1703 + 2 * n}", "DEAT 1760") for n in range(number)]
            return self.told(person("P", "Gil /Melro/", "M", "DEAT 1994"), *children, family("F", "P", "", *(f"C{n}" for n in range(number))))
        self.assertTrue(father_of(1).endswith("One date or one link is wrong."))
        self.assertTrue(father_of(2).endswith("The same happens with 1 other relative: @C1@ Ana Melro."))
        self.assertTrue(father_of(6).endswith("The same happens with 5 other relatives: @C1@ Ana Melro, @C2@ Ana Melro, @C3@ Ana Melro, @C4@ Ana Melro and @C5@ Ana Melro."))
        self.assertTrue(father_of(7).endswith("@C5@ Ana Melro, and more."))
        grandparents = (person("P0", "Rosa /Papoila/", "F", "BIRT 1847"), person("Q", "Ivo /Melro/", "M", "BIRT 1846"))
        child, grandchild = person("P1", "Gil /Melro/", "M"), person("P2", "Zita /Melro/", "F", "BIRT 1850")
        both = self.told(*grandparents, child, grandchild, family("F0", "Q", "P0", "P1"), family("F1", "P1", "", "P2"))
        self.assertIn("@P0@ Rosa Papoila (born 1847), mother of @P1@", both)
        self.assertTrue(both.endswith("The same happens with 1 other relative: @Q@ Ivo Melro."), both)

    def test_one_more_relative_makes_a_new_finding(self) -> None:
        """Somebody has looked at the finding and set it aside. Then another grandchild with the same fault comes in."""
        def key(*others: str) -> str:
            records = self.records(("BIRT 1847",), (), ("BIRT 1850",)) + [person(f"Q{n}", "Ivo /Melro/", "M", life) for n, life in enumerate(others)]
            more = [family(f"F2{n}", "P1", "", f"Q{n}") for n in range(len(others))]
            (finding,) = check(*records, *more, only=["undated-between"])["findings"]
            return finding["key"]
        self.assertEqual(len({key(), key("BIRT 1852"), key("BIRT 1853"), key("BIRT 1852", "BIRT 1853")}), 4)
        self.assertEqual(key(), key("BIRT 1890"))

    def test_two_wrong_links_are_told_apart(self) -> None:
        records = self.records(("BIRT 1847",), (), ("BIRT 1850",))
        report = check(*records, *[record.replace("@P", "@Q").replace("@F", "@G") for record in records], only=["undated-between"])
        self.assertEqual([f["records"][0] for f in report["findings"]], ["@P0@", "@Q0@"])

    def test_dates_of_people_who_may_be_living_are_not_used(self) -> None:
        """The middle one was at home in 1990. Neither the date nor what follows from it may show."""
        for hidden in ("RESI 1990", "RESI 3 MAY 2001", "BIRT 1950"):
            message = self.line(("BIRT 1847", "DEAT 1910"), (hidden,), ("BIRT 1850", "DEAT 1910"))
            self.assertIn("@P0@ Rosa Papoila (born 1847), mother of @P1@ (possibly living), father of @P2@ Zita Melro (born 1850). By the first date the last one was born in 1874 at the earliest.", message)
        self.assertEqual(self.line(("BIRT 1990",), (), ("BIRT 1950",)), "")
        self.assertEqual(self.line(("BIRT 1940", "DEAT 2001"), (), sexes="MF", wedding="1951", partner=""), "")  # her husband may be living

    def test_a_ring_of_parents_comes_to_an_end(self) -> None:
        """Somebody is the own grandfather. Another test tells that."""
        records = self.records(("BIRT 1700",), (), ())
        self.assertEqual(self.told(*records, family("R", "", "P2", "P0")), "")
        self.assertEqual(self.told(person("P", "Gil /Melro/", "M", "BIRT 1700"), family("F", "P", "", "P")), "")

    def test_a_long_way_has_an_end(self) -> None:
        """Six steps: that is a great-great-great-great-grandchild."""
        def steps(number: int) -> str:
            people = [person(f"L{n}", "Gil /Melro/", "M", *(["BIRT 1700"] if n in (0, number) else [])) for n in range(number + 1)]
            return self.told(*people, *(family(f"F{n}", f"L{n}", "", f"L{n + 1}") for n in range(number)))
        self.assertIn("born in 1784 at the earliest", steps(6))
        self.assertEqual(steps(7), "")


class OwnAncestorTests(unittest.TestCase):
    """The links between parents and children go round in a circle."""
    A, B, C = person("A", "Ivo /Melro/", "M"), person("B", "Gil /Melro/", "M"), person("C", "Zita /Melro/", "F", "DEAT 1790")

    def told(self, *records: str) -> list[str]:
        report = check(*records, only=["own-ancestor"])
        self.assertEqual({f["level"] for f in report["findings"]} - {"error"}, set())
        return [f["message"] for f in report["findings"]]

    def test_father_and_son_of_each_other(self) -> None:
        records = (self.A, self.B, family("F", "A", "", "B"), family("G", "B", "", "A"))
        self.assertEqual(self.told(*records), [
            "These links make somebody their own ancestor: @A@ (possibly living), child of @B@ (possibly living), child of @A@ (possibly living). One of them is wrong."])
        self.assertEqual(one(check(*records), "own-ancestor")["records"], ["@A@", "@B@", "@G@", "@F@"])

    def test_every_circle_once(self) -> None:
        self.assertEqual(self.told(self.C, family("F", "", "C", "C")), ["These links make somebody their own ancestor: @C@ Zita Melro, child of @C@ Zita Melro. One of them is wrong."])
        ring = (self.A, self.B, self.C, family("F", "A", "", "C"), family("G", "", "C", "B"), family("K", "B", "", "A"))
        (message,) = self.told(*ring)
        self.assertIn("@A@ Ivo Melro, child of @B@ Gil Melro, child of @C@ Zita Melro, child of @A@ Ivo Melro", message)
        two = [record.replace("@A@", "@D@").replace("@B@", "@E@").replace("@F@", "@L@").replace("@G@", "@M@") for record in (self.A, self.B, family("F", "A", "", "B"), family("G", "B", "", "A"))]
        self.assertEqual(len(self.told(*ring, *two)), 2)

    def test_adoption_and_common_ancestors_are_no_circle(self) -> None:
        adopted = person("A", "Ivo /Melro/", "M", "+1 FAMC @G@\n2 PEDI adopted")
        self.assertEqual(self.told(adopted, self.B, family("F", "A", "", "B"), family("G", "B", "", "A")), [])
        self.assertEqual(self.told(self.A, self.B, self.C, family("F", "A", "", "B", "C"), family("G", "B", "C", "D"), person("D", "Tecla /Melro/", "F")), [])

    def test_a_couple_in_direct_line(self) -> None:
        """A man and his granddaughter stand as husband and wife. No word about a dispensation makes that right."""
        records = (person("A", "Ivo /Melro/", "M", "DEAT 1750"), person("B", "Gil /Melro/", "M", "DEAT 1760"), self.C, family("F", "A", "", "B"), family("G", "B", "", "C"))
        item = one(check(*records, family("K", "A", "C", extra=["1 NOTE Dispensation for kinship"])), "kin-couple")
        self.assertEqual((item["level"], item["message"]), ("error", "@A@ Ivo Melro is an ancestor of @C@ Zita Melro, 2 steps up, and the two stand as husband and wife. One link is wrong."))
        mother = one(check(self.C, person("D", "Gil /Melro/", "M", "DEAT 1799"), family("F", "", "C", "D"), family("K", "D", "C", wedding="1780")), "kin-couple")
        self.assertIn("@C@ Zita Melro is an ancestor of @D@ Gil Melro, 1 step up", mother["message"])


class WrongMarriageTests(unittest.TestCase):
    """A widower married again. The children of one wife hang on the other one."""

    def tree(self, home: str, birth: str = "1 JUN 1730", second: str = "8 JAN 1740", first_wife_died: str = "2 OCT 1739", extra: str = "") -> dict:
        children = {"F": [], "G": []}
        children[home].append("A")
        return check(
            COUPLE[0], person("W", "Quitéria /Papoila/", "F", "BIRT 8 MAR 1705", f"DEAT {first_wife_died}"),
            person("V", "Zita /Cotovia/", "F", "BIRT 1712", "DEAT 1790"), person("A", "Tomé /Ventoinha/", "M", f"BIRT {birth}", "DEAT 1799", *([extra] if extra else [])),
            family("F", "H", "W", *children["F"], wedding="4 MAY 1725"), family("G", "H", "V", *children["G"], wedding=second),
        )

    def test_a_child_on_the_wrong_marriage(self) -> None:
        item = one(self.tree("G"), "other-marriage")
        self.assertIn("before the birth of the only child of @G@ with @V@", item["message"])
        self.assertEqual((item["level"], set(item["records"])), ("review", {"@H@", "@A@", "@V@", "@W@", "@G@", "@F@"}))
        self.assertIn("Which marriage do they belong to?", item["message"])
        self.assertIn("other-marriage", found(self.tree("G", second="")))

    def test_the_child_on_the_right_marriage(self) -> None:
        self.assertEqual(found(self.tree("F"), "error", "review"), set())
        self.assertEqual(found(self.tree("G", birth="1 JUN 1742"), "error", "review"), set())
        # The first wife was dead at the birth, so a family without a wedding date can be the later one.
        self.assertNotIn("other-marriage", found(self.tree("G", birth="1 JUN 1742", second="")))

    def test_the_last_wedding_before_the_birth_counts(self) -> None:
        report = check(
            COUPLE[0], person("W", "Quitéria /Papoila/", "F", "DEAT 1790"), person("V", "Zita /Cotovia/", "F", "DEAT 1790"), person("U", "Tecla /Melro/", "F", "DEAT 1790"),
            person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1735", "DEAT 1799"),
            family("F", "H", "W", wedding="4 MAY 1725"), family("G", "H", "V", wedding="4 MAY 1732"), family("K", "H", "U", "A"),
        )
        self.assertIn("@G@", one(report, "other-marriage")["records"])
        self.assertNotIn("@F@", one(report, "other-marriage")["records"])

    def test_a_namesake_with_his_own_family_is_not_flagged(self) -> None:
        report = check(
            *COUPLE, family("F", "H", "W", wedding="4 MAY 1725"),
            person("N", "Anselmo /Ventoinha/", "M", "BIRT 1698", "DEAT 1771"), person("V", "Zita /Cotovia/", "F", "BIRT 1702", "DEAT 1790"),
            person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1730", "DEAT 1799"), family("G", "N", "V", "A"),
        )
        self.assertNotIn("other-marriage", found(report))

    def test_a_divorce_or_a_modern_wedding_weakens_the_finding(self) -> None:
        def modern(year: int, *extra: str) -> dict:
            return check(
                person("H", "Anselmo /Ventoinha/", "M", f"BIRT {year - 30}", f"DEAT {year + 9}"), person("W", "Quitéria /Papoila/", "F", f"DEAT {year + 9}"),
                person("V", "Zita /Cotovia/", "F", f"DEAT {year + 9}"), person("A", "Tomé /Ventoinha/", "M", f"BIRT {year}", f"DEAT {year + 8}"),
                family("F", "H", "W", wedding=str(year - 5), extra=extra), family("G", "H", "V", "A"),
            )
        self.assertEqual(one(modern(1905), "other-marriage")["level"], "advice")
        self.assertEqual(one(modern(1805), "other-marriage")["level"], "review")
        self.assertNotIn("other-marriage", found(modern(1905, "1 DIV", "2 DATE 1903")))

    def test_the_text_names_the_other_wife(self) -> None:
        """One matching parent does not clear the text: a right father beside a wrong mother is this very error."""
        text = "+1 NOTE Tomé filho de Anselmo Ventoinha e de sua mulher Quitéria Papoila"
        item = one(self.tree("G", birth="1741", extra=text), "note-parents")
        self.assertEqual(item["records"], ["@A@", "@V@"])
        self.assertIn("names mother Quitéria Papoila, but the tree links @V@", item["message"])
        self.assertNotIn("note-parents", found(self.tree("F", extra=text)))


class OneOrTwoPeopleTests(unittest.TestCase):
    """The questions behind `before link`: who can be meant by a name, and which two records can't be one person."""

    def facts(self, *records: str) -> tr.Facts:
        return tr.Facts(gm.parse_tree(gedcom(*records)), gm.day_of(TODAY))

    def test_who_can_be_meant_beside_somebody_living(self) -> None:
        for hidden, other, meant in (
            (("BIRT 1950",), ("BIRT 1700", "DEAT 1760"), False), (("BIRT 1950",), ("BIRT 1880", "DEAT 1890"), False), (("BIRT 1950",), ("DEAT 1890",), True), (("BIRT 1950",), ("DEAT Y",), True),
            ((), ("BIRT 1700", "DEAT 1760"), True), (("BIRT 1800", "RESI 1990"), ("BIRT 1700", "DEAT 1760"), True),
        ):
            facts = self.facts(person("A", "Lia /Ventoinha/", "F", *hidden), person("B", "Lia /Ventoinha/", "F", *other))
            with self.subTest(hidden=hidden, other=other):
                self.assertEqual((list(facts.living), tr.may_be_meant(facts, "@A@", "@B@"), tr.may_be_meant(facts, "@B@", "@A@")), (["@A@"], meant, meant))

    def test_two_records_whose_families_show_two_people(self) -> None:
        def two(sex: str, *more: str, died: str = "Y") -> bool:
            facts = self.facts(person("A", "Gil /Papoila/", sex, f"DEAT {died}"), person("B", "Gil /Papoila/", sex, "DEAT Y"), *more)
            return tr.two_lives(facts, "@A@", "@B@")
        def child(born: str) -> str:
            return person("C", "Rosa /Papoila/", "F", f"BIRT {born}", "DEAT Y")
        father = person("P", "Rui /Papoila/", "M", "BIRT 1700", "DEAT 1770")
        self.assertTrue(two("M", child("1700"), father, family("F", "A", "", "C"), family("G", "P", "", "B")), "the one had a child in 1700, the father of the other was born then")
        self.assertFalse(two("M", child("1690"), father, family("F", "A", "", "C"), family("G", "P", "", "A"), person("D", "Zita /Papoila/", "F", "BIRT 1690", "DEAT Y"), family("K", "B", "", "D")), "a record that contradicts itself shows nothing about the other one")
        for sex, born, expected in (("M", "1 JUL 1740", False), ("M", "1 MAR 1741", True), ("F", "1 JAN 1740", False), ("F", "2 JAN 1740", True)):
            with self.subTest(sex=sex, born=born):
                couple = ("B", "") if sex == "M" else ("", "B")
                self.assertEqual(two(sex, child(born), family("F", *couple, "C"), died="1 JAN 1740"), expected, "a father can die 300 days before the birth, a mother can't")
        self.assertFalse(two("M", person("C", "Lia /Papoila/", "F", "BIRT 1950"), family("F", "B", "", "C"), died="1 JAN 1930"), "the answer would tell when somebody living was born")

    def test_as_what_somebody_had_grown_up(self) -> None:
        day = gm.day_number(1740, 1, 1, julian=False)
        wife, child = person("W", "Zita /Melro/", "F"), person("C", "Rosa /Papoila/", "F", "BIRT 1738")
        for families, role, born in (((family("F", "A", "W"),), "as a husband", 1726), ((family("F", "A", "", "C"),), "as a father", 1726), ((family("F", "A", ""),), "", None)):
            last, shown, _ = tr._born_by_then(self.facts(person("A", "Gil /Papoila/", "M", "DEAT 1740"), wife, child, *families), "@A@", day)
            with self.subTest(role=role):
                self.assertEqual((shown, gm.year_of(last) if role else None), (role, born))

    def test_brothers_who_died_on_one_day_are_not_called_twins(self) -> None:
        report = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 5 MAR 1770"), person("B", "Gil /Ventoinha/", "M", "BIRT 9 JUL 1731", "DEAT 5 MAR 1770"))
        self.assertIn("the same death date (5 MAR 1770). It can be true, or one date was copied.", one(report, "same-date-relatives")["message"])
        twins = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1770"), person("B", "Gil /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1781"))
        self.assertIn("the same birth date (1 JUN 1726). Twins, or one date copied.", one(twins, "same-date-relatives")["message"])


class CoupleTests(unittest.TestCase):
    def successive(self, first_death: str, second_death: str, own_death: str = "1760") -> dict:
        return check(
            person("W", "Quitéria /Papoila/", "F", "BIRT 1680", f"DEAT {own_death}"),
            person("H1", "Anselmo /Ventoinha/", "M", "BIRT 1678", f"DEAT {first_death}"),
            person("H2", "Baltasar /Cotovia/", "M", "BIRT 1675", f"DEAT {second_death}"),
            family("F1", "H1", "W", wedding="4 MAY 1698"), family("F2", "H2", "W", wedding="6 JUN 1703"),
        )

    def test_exchanged_deaths_of_two_husbands(self) -> None:
        item = one(self.successive("12 NOV 1742", "3 JAN 1700"), "exchanged-deaths")
        self.assertEqual((item["level"], set(item["records"])), ("error", {"@H1@", "@H2@", "@W@", "@F1@", "@F2@"}))
        self.assertEqual(found(self.successive("3 JAN 1700", "12 NOV 1742"), "error", "review"), set())

    def test_exchanged_deaths_of_husband_and_wife(self) -> None:
        item = one(self.successive("12 NOV 1742", "1750", own_death="3 JAN 1700"), "exchanged-deaths")
        self.assertEqual(set(item["records"]), {"@H1@", "@W@", "@F1@", "@F2@"})

    def test_a_child_born_after_the_death_of_the_second_husband(self) -> None:
        def report(born: str) -> dict:
            return check(
                person("W", "Rosa /Papoila/", "F"), person("H1", "Tomé /Ventoinha/", "M", "DEAT 1 JAN 1740"), person("H2", "Gil /Cotovia/", "M", "DEAT 1 MAR 1705"),
                person("A", "Ana /Ventoinha/", "F", "BIRT 3 MAY 1700"), person("B", "Eva /Cotovia/", "F", f"BIRT {born}"), family("F1", "H1", "W", "A"), family("F2", "H2", "W", "B"))
        self.assertNotIn("exchanged-deaths", found(report("1 SEP 1705")))
        self.assertIn("exchanged-deaths", found(report("1 MAR 1706")))
        self.assertIn("exchanged-deaths", found(self.successive("12 NOV 1742", "1 MAR 1703")), "without a child nobody was married after his death")

    def test_second_marriage_while_the_first_spouse_lives(self) -> None:
        self.assertEqual(one(self.successive("12 NOV 1742", "1750"), "remarried-too-early")["level"], "review")

    def test_two_weddings_in_little_more_than_a_year(self) -> None:
        """Two records were joined into one man, who then married two women within a week. No check said a word."""
        def report(second: str, *death: str, first: str = "4 MAY 1725", partner: str = "C", extra: tuple[str, ...] = (), child: str = "") -> dict:
            return check(
                person("A", "Anselmo /Ventoinha/", "M", "BIRT 1700", "DEAT 1770"), person("B", "Rosa /Papoila/", "F", *death), person("C", "Zita /Cotovia/", "F", "DEAT 1775"),
                person("K", "Gil /Ventoinha/", "M", "BIRT 20 MAY 1725", "DEAT 1790"), family("F", "A", "B", *child.split(), wedding=first, extra=extra), family("G", "A", partner, wedding=second),
            )
        for second, days in (("5 MAY 1725", "1 day"), ("11 MAY 1725", "7 days"), ("8 JUN 1726", "400 days")):
            for death in ("DEAT Y", "DEAT AFT 4 MAY 1725", "DEAT AFT 1720"):
                with self.subTest(second=second, death=death):
                    item = one(report(second, death), "remarried-too-early")
                    self.assertEqual((item["level"], set(item["records"])), ("review", {"@A@", "@B@", "@C@", "@F@", "@G@"}))
                    self.assertIn(f"@A@ Anselmo Ventoinha married @B@ Rosa Papoila on 4 MAY 1725 and @C@ Zita Cotovia only {days} later, and no death stands between the two. ", item["message"])
        silent = {
            "401 days": report("9 JUN 1726", "DEAT Y"),
            "buried between the two": report("11 JAN 1726", "DEAT 1 DEC 1725"), "on the day of the second": report("11 JAN 1726", "DEAT 11 JAN 1726"),
            "a year that reaches between": report("11 JAN 1726", "DEAT 1725"), "the other year": report("11 JAN 1726", "DEAT 1726"), "before the second": report("11 JAN 1726", "DEAT BEF 11 JAN 1726"),
            "divorced": report("11 JAN 1726", "DEAT Y", extra=("1 DIV Y",)),
            "only the year of the first": report("11 JAN 1726", "DEAT Y", first="1725"), "only the year of the second": report("1726", "DEAT Y"), "about": report("ABT 11 JAN 1726", "DEAT Y"),
            "a child and no wedding": report("11 JAN 1726", "DEAT Y", first="", child="K"),
            "one wife twice": report("11 MAY 1725", "DEAT Y", partner="B"),
        }
        for why, answer in silent.items():
            with self.subTest(why):
                self.assertNotIn("remarried-too-early", found(answer))

    def test_two_weddings_of_somebody_who_may_be_living(self) -> None:
        def report(**living: str) -> dict:
            lives = {"A": ("BIRT 1910", "DEAT 3 JUN 1990"), "B": ("BIRT 1911", "DEAT Y"), "C": ("BIRT 1912", "DEAT 5 JUN 1992"), **{who: (f"BIRT {born}",) for who, born in living.items()}}
            return check(
                person("A", "Anselmo /Ventoinha/", "M", *lives["A"]), person("B", "Rosa /Papoila/", "F", *lives["B"]), person("C", "Zita /Cotovia/", "F", *lives["C"]),
                family("F", "A", "B", wedding="4 MAY 1940"), family("G", "A", "C", wedding="11 MAY 1940"))
        self.assertIn("only 7 days later", one(report(), "remarried-too-early")["message"])
        for who in "ABC":
            with self.subTest(who):
                self.assertNotIn("remarried-too-early", found(report(**{who: "1920"})))

    def test_a_wedding_day_that_stands_elsewhere_in_the_family(self) -> None:
        def item(*records: str) -> tuple[str, str]:
            finding = one(check(*COUPLE, *records), "wedding-date-copied")
            return finding["level"], finding["message"]
        child = person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1790")
        bride = person("V", "Zita /Cotovia/", "F", "DEAT 1790")
        level, text = item(child, bride, family("F", "H", "W", "A", wedding="7 MAY 1750"), family("G", "A", "V", wedding="7 MAY 1750"))
        self.assertEqual(level, "error")
        self.assertIn("The wedding of @H@ Anselmo Ventoinha and @W@ Quitéria Papoila (7 MAY 1750) has exactly the same date as the wedding of their child @A@ Tomé Ventoinha", text)
        self.assertEqual(item(family("F", "H", "W", wedding="3 FEB 1700"))[0], "error")
        self.assertEqual(item(child, family("F", "H", "W", "A", wedding="1 JUN 1726"))[0], "review")
        self.assertNotIn("wedding-date-copied", found(check(*COUPLE, child, family("F", "H", "W", "A", wedding="JUN 1726"))))
        for note, level in ((), "error"), (("+1 NOTE Baptized as an adult, on the day of the wedding.",), ""):
            groom = person("G", "Gil /Cotovia/", "M", "BIRT 3 MAY 1715", "BAPM 1 MAY 1740", *note, "DEAT 1790")
            hits = [f["level"] for f in check(groom, person("V", "Zita /Melro/", "F"), family("F", "G", "V", wedding="1 MAY 1740"))["findings"] if f["test"] == "wedding-date-copied"]
            self.assertEqual(hits, [level] * bool(level))

    def test_brother_and_sister_are_no_couple(self) -> None:
        def couple(*parents: str) -> dict:
            return check(
                *COUPLE, person("A", "Tomé /Ventoinha/", "M", "DEAT 1790"), person("B", "Zita /Melro/", "F", "DEAT 1791"), family("K", "A", "B", extra=("1 NOTE Dispensation for kinship",)), *parents)
        item = one(couple(family("F", "H", "W", "A", "B")), "kin-couple")
        self.assertEqual(item["level"], "error")
        self.assertIn("@A@ Tomé Ventoinha and @B@ Zita Melro stand as husband and wife, but in this tree they have the same parents: ", item["message"])
        self.assertLessEqual({"@H@", "@W@", "@A@", "@B@", "@K@"}, set(item["records"]))
        self.assertIn("a parent in common: @H@", one(couple(family("F", "H", "W", "A"), family("G", "H", "", "B")), "kin-couple")["message"])
        silent = check(*COUPLE, person("A", "Tomé /Ventoinha/", "M", "DEAT 1790"), person("B", "Zita /Melro/", "F", "DEAT 1791"), family("K", "A", "B"), family("F", "H", "W", "A", "B"))
        self.assertEqual([item["level"] for item in silent["findings"] if item["test"] == "kin-couple"], ["error"], "said once, and not a second time as a couple of cousins")

    def test_the_same_couple_twice_is_for_review_and_never_for_merging(self) -> None:
        def twice(second_husband: str, second_wedding: str) -> dict:
            return check(
                *COUPLE, family("F", "H", "W", wedding="4 MAY 1725"),
                person("H2", second_husband, "M", "DEAT 1770"), person("W2", "Quiteria /Papoilla/", "F", "DEAT 1775"),
                family("F2", "H2", "W2", wedding=second_wedding),
            )
        for husband, wedding in (("Anselmo /Ventoinha/", ""), ("Anselmo /Ventoinha/", "4 MAY 1725")):
            item = one(twice(husband, wedding), "duplicate-couple")
            self.assertEqual(item["level"], "review")
            self.assertIn("Never merge automatically", item["message"])
        self.assertNotIn("duplicate-couple", found(twice("Anselmo /Ventoinha/", "4 MAY 1745")))
        same_people = check(*COUPLE, family("F", "H", "W"), family("F2", "H", "W"))
        self.assertIn("same two people", one(same_people, "duplicate-couple")["message"])

    def test_the_younger_and_the_elder_are_not_duplicates(self) -> None:
        report = check(
            person("A", "Tomé /Papoila/, o moço", "M", "BIRT 1 JUN 1700", "DEAT 1770"), person("B", "Tomé /Papoila/, o velho", "M", "BIRT 1 JUN 1700", "DEAT 1771"),
        )
        self.assertNotIn("duplicate-person", found(report))


class DuplicateAndNameTests(unittest.TestCase):
    def test_one_person_entered_twice(self) -> None:
        report = check(
            person("A", "Thomé /Roiz/", "M", "BIRT 1 JUN 1700", "DEAT 1770"), person("B", "Tomé /Rodrigues/", "M", "BIRT 1 JUN 1700"),
            person("C", "Tomé /Rodrigues/", "M", "BIRT 7 AUG 1700", "DEAT 1770"),
        )
        self.assertEqual(one(report, "duplicate-person")["records"], ["@A@", "@B@"])

    def test_two_cards_stay_together_when_one_birthday_is_corrected(self) -> None:
        """The birthday was a copy of the baptism. Once one card said "before", the other card of the same person was not found any more."""
        def cards(first: str, *second: str) -> tuple[str, str]:
            return person("A", "Gil /Papoila/", "M", first, "BAPM 28 MAY 1721"), person("B", "Gil /Papoila/", "M", *second)

        parents = (person("H", "Anselmo /Papoila/", "M", "BIRT 1690", "DEAT 1770"), person("W", "Quitéria /Melro/", "F", "BIRT 1695", "DEAT 1775"), family("F", "H", "W", "A", "B"))
        for first, day in (("BIRT 28 MAY 1721", "birth date"), ("BIRT BEF 29 MAY 1721", "birth or baptism date"), ("BIRT 1721", "birth or baptism date")):
            with self.subTest(first):
                item = one(check(*cards(first, "BIRT 28 MAY 1721"), *parents), "duplicate-person")
                self.assertEqual(item["records"], ["@A@", "@B@"])
                self.assertIn(f"@A@ Gil Papoila and @B@ Gil Papoila may be one person entered twice: they share the name and the {day} (28 MAY 1721)", item["message"])
                self.assertEqual(item["message"].count("date"), 1)  # a day is named once, also when it is the birthday of both
                lives = check(*cards(first, "BIRT 28 MAY 1721", "DEAT 9 AUG 1801"), person("C", "Rosa /Cotovia/", "F", "BIRT 1725"), family("G", "A", "C", wedding="1750", extra=("1 EVEN", "2 TYPE x")))
                self.assertNotIn("one-day-two-lives", found(lives))
        for first in ("BIRT 28 MAY 1721", "BIRT BEF 29 MAY 1721"):
            first_card = person("A", "Gil /Papoila/", "M", first, "BAPM 28 MAY 1721", "DEAT 3 MAR 1790")
            self.assertIn("(28 MAY 1721), but the deaths lie at least 11 years apart", one(check(first_card, cards("", "BIRT 28 MAY 1721", "DEAT 9 AUG 1801")[1]), "one-day-two-lives")["message"])
        self.assertNotIn("duplicate-person", found(check(*cards("BIRT 20 MAY 1721", "BIRT 28 MAY 1721"), *parents)))  # two birthdays are two children

    def twice(self, first: str, second: str, *second_parents: str) -> dict:
        father, mother = second_parents or ("Anselmo /Ventoinha/", "Quitéria /Cotovia/")
        return check(
            *COUPLE, person("A", first, "M", "BIRT 1 JUN 1730", "DEAT 1790"), family("F", "H", "W", "A"),
            person("H2", father, "M", "BIRT 1701", "DEAT 1771"), person("W2", mother, "F", "BIRT 1706", "DEAT 1776"),
            person("B", second, "M", "BIRT 1 JUN 1730"), family("G", "H2", "W2", "B"),
        )

    def test_a_longer_and_a_shorter_surname(self) -> None:
        """The day, one name inside the other and the names of the relatives must all agree."""
        report = self.twice("Tomé /Ventoinha/", "Tomé Lagarto /Ventoinha/")
        item = one(report, "duplicate-person")
        self.assertEqual((item["level"], item["records"]), ("review", ["@A@", "@B@"]))
        self.assertIn("the first name, the names of both parents and the birth date", item["message"])
        self.assertNotIn("duplicate-person", found(self.twice("Tomé /Ventoinha/", "Tomé /Lagarto/")))
        self.assertNotIn("duplicate-person", found(self.twice("Tomé /Ventoinha/", "Tomé Lagarto /Ventoinha/", "Baltasar /Ventoinha/", "Tecla /Cotovia/")))

    def test_a_smaller_group_inside_a_larger_one_is_not_repeated(self) -> None:
        birth = "BIRT 1 JUN 1700"
        report = check(
            person("A", "Tomé /Papoila/", "M", birth, "DEAT 3 MAY 1770"), person("B", "Tomé /Papoila/", "M", birth, "DEAT 3 MAY 1770"),
            person("C", "Tomé /Papoila/", "M", birth),
        )
        self.assertEqual(one(report, "duplicate-person")["records"], ["@A@", "@B@", "@C@"])

    def test_two_children_of_one_name_and_one_grown_person(self) -> None:
        def brothers(second: str, *elder: str) -> dict:
            return check(
                *COUPLE, person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", *elder), person("B", second, "M", "BIRT 9 JUL 1731", "DEAT 1799"),
                person("V", "Zita /Cotovia/", "F", "DEAT 1790"), family("F", "H", "W", "A", "B", wedding="4 MAY 1725"), family("G", "B", "V"),
            )
        item = one(brothers("Tomé /Ventoinha/"), "same-name-children")
        self.assertEqual((item["level"], item["records"]), ("review", ["@B@", "@A@", "@F@"]))
        self.assertIn("which of the two grew up?", item["message"])
        elder, younger = person("Z", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726"), person("B", "Tomé /Ventoinha/", "M", "BIRT 9 JUL 1731", "DEAT 1799")
        ordered = one(check(*COUPLE, elder, younger, person("V", "Zita /Cotovia/", "F", "DEAT 1790"), family("F", "H", "W", "B", "Z"), family("G", "B", "V")), "same-name-children")
        self.assertIn("@Z@ Tomé Ventoinha (born 1 JUN 1726) and @B@ Tomé Ventoinha (born 9 JUL 1731) are children of one couple", ordered["message"])
        self.assertNotIn("same-name-children", found(brothers("Tomé /Ventoinha/", "DEAT 3 JUN 1728")))
        self.assertNotIn("same-name-children", found(brothers("Tomé /Ventoinha/, o moço")))
        self.assertNotIn("same-name-children", found(brothers("Rui /Ventoinha/")))

    def test_a_name_used_again_after_a_child_died_is_normal(self) -> None:
        report = household(
            person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 3 JUN 1726"), person("B", "Tomé /Ventoinha/", "M", "BIRT 9 JUL 1729", "DEAT 1790"),
        )
        self.assertNotIn("duplicate-person", found(report))

    def test_equal_names_of_the_parents_do_not_join_a_dead_child_with_a_later_one(self) -> None:
        def other_record(*facts: str) -> dict:
            """A couple of the same names who died at other times, with a child who has the name of the dead one."""
            return check(
                *COUPLE, person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 3 JUN 1726"), family("F", "H", "W", "A"),
                person("H2", "Anselmo /Ventoinha/", "M", "DEAT 1790"), person("W2", "Quitéria /Papoila/", "F"),
                person("B", "Tomé /Ventoinha/", "M", *facts), family("G", "H2", "W2", "B"),
            )
        self.assertIn("the names of both parents", one(other_record("BIRT 1726"), "duplicate-person")["message"])
        self.assertNotIn("duplicate-person", found(other_record("BIRT 9 JUL 1727")))
        self.assertNotIn("duplicate-person", found(other_record("BAPM 9 JUL 1726")))
        same_day = one(other_record("BIRT 1 JUN 1726", "OCCU 1750"), "duplicate-person")
        self.assertIn("the birth date (1 JUN 1726)", same_day["message"])  # one of the two records holds a wrong date

    def test_a_reason_is_not_given_twice(self) -> None:
        birth = "BIRT 1 JUN 1730"
        report = check(
            person("X", "Tomé /Ventoinha/", "M", birth), person("V1", "Zita /Melro/", "F"), family("K1", "X", "V1"),
            person("Y", "Tomé Lagarto /Ventoinha/", "M", birth), person("V2", "Zita /Melro/", "F"), family("K2", "Y", "V2"),
            person("Z", "Tomé Lagarto Rico /Ventoinha/", "M", birth), *COUPLE, family("F", "H", "W", "Y"),
            person("H2", "Anselmo /Ventoinha/", "M", "DEAT 1790"), person("W2", "Quitéria /Papoila/", "F"), family("G", "H2", "W2", "Z"),
        )
        reasons = {tuple(f["records"]): f["message"] for f in report["findings"] if f["test"] == "duplicate-person"}
        self.assertIn("they share the first name, the name of the husband or wife and the birth date", reasons["@X@", "@Y@"])
        self.assertIn("they share the first name and the names of both parents.", reasons["@Y@", "@Z@"])

    def test_odd_names(self) -> None:
        names = {"Tomé 2 /Papoila/": "review", "Tomé Papoila /Papoila/": "review", "//": "advice", "Unknown //": "advice"}
        for name, level in names.items():
            with self.subTest(name=name):
                self.assertEqual(one(check(person("A", name, "M", "DEAT 1770")), "odd-name")["level"], level)
        self.assertNotIn("odd-name", found(check(person("A", "Tomé de Sá de Sousa", "M", "DEAT 1770"))))

    def test_a_whole_name_in_quotes_is_not_repeated_when_the_person_may_be_living(self) -> None:
        for name in ('"Lia Ventoinha"', "(Lia Ventoinha)", "Lia Lia /Ventoinha/", "Lia 2 /Ventoinha/"):
            with self.subTest(name=name):
                item = one(check(person("A", name, "F", "BIRT 1975")), "odd-name")
                self.assertIn("@A@ (possibly living)", item["message"])
                self.assertNotRegex(item["message"], "Lia|Ventoinha|2")
        self.assertIn('"(Lia Ventoinha)"', one(check(person("A", "(Lia Ventoinha)", "F", "DEAT 1770")), "odd-name")["message"])

    def test_the_name_field_of_somebody_dead_can_name_somebody_living(self) -> None:
        """Only the first name and surname of the dead person are left then, in every finding."""
        lia = person("L", "Lia /Ventoinha/", "F", "BIRT 1975")
        mother = person("M", "Rosa /Papoila/ mother of Lia Ventoinha", "F", "BIRT 1750", "DEAT 1740")
        item = one(check(lia, mother), "event-order")
        self.assertIn("@M@ Rosa Papoila: death (1740) stands before the birth (1750)", item["message"])
        self.assertNotIn("Lia", item["message"])
        self.assertIn("@M@ Rosa Papoila mother of Lia Ventoinha", one(check(mother), "event-order")["message"])

    def test_a_placeholder_is_not_a_parent(self) -> None:
        father = person("H", "Pai /Desconhecido/", "M")
        child = person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1790")
        item = one(check(father, COUPLE[1], child, family("F", "H", "W", "A")), "odd-name")
        self.assertEqual((item["level"], item["records"]), ("review", ["@H@", "@F@"]))
        self.assertIn("Leave an unknown place empty", item["message"])


class OneNameTests(unittest.TestCase):
    """Two cards of one name that contradict each other. A pair is reported once, by the test that says most."""

    def two_homes(self, first: tuple, second: tuple, father: str = "Baltasar /Ventoinha/", mother: str = "Quitéria /Papoila/") -> dict:
        """Tomé stands with Anselmo and Quitéria, and once more with another couple."""
        return check(
            *COUPLE, person("A", "Tomé /Ventoinha/", "M", *first), family("F", "H", "W", "A"),
            person("H2", father, "M", "DEAT 1790"), person("W2", mother, "F", "DEAT 1791"),
            person("B", "Tomé /Ventoinha/", "M", *second), family("G", "H2", "W2", "B"),
        )

    def test_one_birth_date_and_two_fathers(self) -> None:
        birth = ("BIRT 1 JUN 1730",)
        report = self.two_homes(birth, birth)
        item = one(report, "one-person-other-parents")
        self.assertEqual((item["level"], item["records"]), ("review", ["@A@", "@B@", "@F@", "@G@"]))
        self.assertIn("one birth date (1 JUN 1730), but not the same father (@H@ Anselmo Ventoinha and @H2@ Baltasar Ventoinha).", item["message"])
        self.assertIn("take the parents from it", item["message"])
        self.assertNotIn("mother", item["message"])
        self.assertNotIn("duplicate-person", found(report))
        both = one(self.two_homes(("BURI 3 MAY 1780",), ("BURI 3 MAY 1780",), mother="Zita /Cotovia/"), "one-person-other-parents")
        self.assertIn("one burial date (3 MAY 1780), but not the same father", both["message"])
        self.assertIn("and not the same mother (@W@ Quitéria Papoila and @W2@ Zita Cotovia)", both["message"])

    def test_two_spellings_of_a_parent_are_not_two_parents(self) -> None:
        birth = ("BIRT 1 JUN 1730",)
        for father in ("Ancelmo /Ventoinha/", "José Anselmo /Ventoinha/", "Unknown /Ventoinha/", "A. /Ventoinha/"):
            with self.subTest(father):
                self.assertNotIn("one-person-other-parents", found(self.two_homes(birth, birth, father)))
        self.assertNotIn("one-person-other-parents", found(self.two_homes(birth, ("BIRT ABT 1730",))))
        self.assertNotIn("one-person-other-parents", found(self.two_homes(birth, ("BIRT 2 JUN 1730",))))

    def test_people_who_are_told_apart_are_not_one(self) -> None:
        birth = "BIRT 1 JUN 1730"
        for name, sex in (("Tomé /Ventoinha/, o moço", "M"), ("Tomé /Ventoinha/", "F")):
            with self.subTest(name + sex):
                report = check(
                    *COUPLE, person("A", "Tomé /Ventoinha/, o velho", "M", birth), family("F", "H", "W", "A"),
                    person("H2", "Baltasar /Melro/", "M"), person("B", name, sex, birth), family("G", "H2", "", "B"),
                )
                self.assertNotIn("one-person-other-parents", found(report))

    def test_three_cards_give_one_finding(self) -> None:
        birth = "BIRT 1 JUN 1730"
        third = (person("H3", "Rui /Melro/", "M"), person("C", "Tomé /Ventoinha/", "M", birth), family("K", "H3", "", "C"))
        report = check(
            *COUPLE, person("A", "Tomé /Ventoinha/", "M", birth), family("F", "H", "W", "A"),
            person("H2", "Baltasar /Melro/", "M"), person("B", "Tomé /Ventoinha/", "M", birth), family("G", "H2", "", "B"), *third,
        )
        self.assertEqual(one(report, "one-person-other-parents")["records"], ["@A@", "@B@", "@C@", "@F@", "@G@", "@K@"])

    def test_one_death_date_and_two_births(self) -> None:
        death = "DEAT 5 MAR 1770"
        def lives(first: str, second: str, *more: str) -> dict:
            return check(person("A", "Tomé /Ventoinha/", "M", first, death), person("B", "Tomé Rui /Ventoinha/", "M", second, death, *more))
        item = one(lives("BIRT 3 MAY 1700", "BIRT 1 JUN 1714"), "one-day-two-lives")
        self.assertEqual((item["level"], item["records"]), ("review", ["@A@", "@B@"]))
        self.assertIn("one death date (5 MAR 1770), but the births lie at least 14 years apart (born 3 MAY 1700 and born 1 JUN 1714)", item["message"])
        self.assertIn("Read the act of that day", item["message"])
        for second in ("BIRT 1701", "BIRT ABT 1709", "OCCU 1750"):
            with self.subTest(second):
                self.assertNotIn("one-day-two-lives", found(lives("BIRT 3 MAY 1700", second)))
        on_hold = lives("BIRT 3 MAY 1700", "OCCU 1750", "+1 BIRT", "+2 _DISPUTED_DATE 1 JUN 1714")
        self.assertNotIn("one-day-two-lives", found(on_hold))
        births = check(
            person("A", "Tomé /Ventoinha/", "M", "BAPM 3 MAY 1700", "DEAT 1740"), person("B", "Tomé /Ventoinha/", "M", "BAPM 3 MAY 1700", "BURI 9 JAN 1761"),
        )
        self.assertIn("one baptism date (3 MAY 1700), but the deaths lie at least 19 years apart", one(births, "one-day-two-lives")["message"])
        three = check(*(person(pid, "Tomé /Ventoinha/", "M", f"BIRT {born}", death) for pid, born in (("A", "3 MAY 1700"), ("B", "1 JUN 1714"), ("C", "9 JUL 1732"))))
        self.assertIn("but the births lie at least 32 years apart", one(three, "one-day-two-lives")["message"])

    def test_inside_one_family_only_the_older_test_speaks(self) -> None:
        report = household(
            person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 5 MAR 1770"), person("B", "Tomé /Ventoinha/", "M", "BIRT 9 JUL 1731", "DEAT 5 MAR 1770"),
        )
        self.assertIn("same-date-relatives", found(report))
        self.assertNotIn("one-day-two-lives", found(report))
        father = check(
            person("A", "Tomé /Ventoinha/", "M", "BIRT 1700", "DEAT 5 MAR 1770"), person("B", "Tomé /Ventoinha/", "M", "BIRT 1730", "DEAT 5 MAR 1770"), family("F", "A", "", "B"),
        )
        self.assertNotIn("one-day-two-lives", found(father))

    def test_one_part_of_a_date_differs_between_two_cards(self) -> None:
        for second, slip in (
            ("BIRT 3 APR 1731", "another year of birth (3 APR 1730 and 3 APR 1731)"), ("BIRT 3 AUG 1730", "another month of birth (3 APR 1730 and 3 AUG 1730)"),
            ("BIRT 8 APR 1730", "another day of birth (3 APR 1730 and 8 APR 1730)"),
        ):
            with self.subTest(second):
                report = self.two_homes(("BIRT 3 APR 1730",), (second,), "Anselmo /Cotovia/")
                item = one(report, "copies-differ")
                self.assertEqual((item["level"], item["records"]), ("review", ["@A@", "@B@"]))
                self.assertIn(slip, item["message"])
                self.assertIn("Look at the act, then correct every card.", item["message"])
                self.assertNotIn("duplicate-person", found(report))
        self.assertNotIn("copies-differ", found(self.two_homes(("BIRT 3 APR 1730",), ("BIRT 8 AUG 1730",), "Anselmo /Cotovia/")))
        self.assertNotIn("copies-differ", found(self.two_homes(("BIRT 3 APR 1730",), ("BIRT APR 1731",), "Anselmo /Cotovia/")))
        self.assertNotIn("copies-differ", found(self.two_homes(("BIRT 3 APR 1730",), ("BIRT 3 APR 1731",))))  # another father

    def test_birth_and_baptism_of_two_cards_give_one_finding(self) -> None:
        item = one(self.two_homes(("BIRT 3 APR 1730", "BAPM 9 APR 1730"), ("BIRT 3 APR 1731", "BAPM 9 APR 1731"), "Anselmo /Cotovia/"), "copies-differ")
        self.assertIn("another year of birth (3 APR 1730 and 3 APR 1731) and another year of baptism (9 APR 1730 and 9 APR 1731)", item["message"])

    def test_a_wife_of_one_name_also_shows_that_two_cards_are_one_person(self) -> None:
        def husbands(second_wife: str) -> dict:
            return check(
                person("A", "Tomé /Ventoinha/", "M", "DEAT 3 APR 1790"), person("V", "Zita /Melro/", "F"), family("F", "A", "V"),
                person("B", "Tomé /Ventoinha/", "M", "DEAT 3 APR 1799"), person("V2", second_wife, "F"), family("G", "B", "V2"),
            )
        self.assertIn("another year of death", one(husbands("Zita /Melro/"), "copies-differ")["message"])
        self.assertNotIn("copies-differ", found(husbands("Zita /Lagarto/")))

    def test_two_records_that_lived_in_other_times_are_not_proposed(self) -> None:
        """Both have parents of one name, and no date. The dates of their children or of the parents show two people."""
        def proposed(first: str, second: str, tag: str = "child") -> bool:
            people, families = [], []
            for n, day in enumerate((first, second)):
                people += [person(f"A{n}", "Tomé /Ventoinha/", "M", "+1 DEAT Y"), person(f"M{n}", "Zita /Melro/", "F")]
                people += [person(f"F{n}", "Gil /Ventoinha/", "M", *([f"BIRT {day}"] if tag == "father" else []))]
                people += [person(f"C{n}", f"{('Rui', 'Ana')[n]} /Ventoinha/", "MF"[n], *([f"BIRT {day}"] if tag == "child" else []))]
                wedding = f"{n + 3} MAR 168{n}" if tag == "child" else ""  # two wedding days, so the couples are not taken for one
                families += [family(f"P{n}", f"F{n}", f"M{n}", f"A{n}", wedding=wedding), family(f"Q{n}", f"A{n}", "", f"C{n}")]
            return any(f["test"] == "duplicate-person" and "@A0@" in f["records"] and "@A1@" in f["records"] for f in check(*people, *families)["findings"])

        self.assertTrue(proposed("3 MAY 1700", "4 JUN 1750"))
        self.assertFalse(proposed("3 MAY 1700", "4 JUN 1790"))
        self.assertTrue(proposed("3 MAY 1700", "4 JUN 1750", "father"))
        self.assertFalse(proposed("3 MAY 1700", "4 JUN 1790", "father"))

    def test_a_child_born_after_the_death_on_the_other_record(self) -> None:
        def proposed(born: str) -> bool:
            parents = [record for n in "12" for record in (person(f"F{n}", "Gil /Ventoinha/", "M"), person(f"M{n}", "Zita /Melro/", "F"))]
            report = check(
                person("A", "Tomé /Ventoinha/", "M", "DEAT 1 MAR 1735"), person("B", "Tomé /Ventoinha/", "M", "+1 DEAT Y"), person("C", "Rui /Ventoinha/", "M", f"BIRT {born}"),
                *parents, family("P1", "F1", "M1", "A", wedding="3 MAR 1680"), family("P2", "F2", "M2", "B", wedding="4 MAR 1681"), family("F", "B", "", "C"))
            return any(f["test"] == "duplicate-person" and "@A@" in f["records"] for f in report["findings"])
        self.assertTrue(proposed("1 SEP 1735"))
        self.assertFalse(proposed("1 SEP 1736"))

    def test_a_later_child_of_the_same_couple_is_not_a_copy(self) -> None:
        report = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 3 APR 1730", "DEAT 1731"), person("B", "Tomé /Ventoinha/", "M", "BIRT 3 APR 1735", "DEAT 1790"))
        self.assertNotIn("copies-differ", found(report))

    def test_one_part_of_a_wedding_differs_between_two_families(self) -> None:
        def couples(second: str, *more: str) -> dict:
            others = person("H2", "Anselmo /Ventoinha/", "M"), person("W2", "Quitéria /Papoila/", "F")
            return check(*COUPLE, *others, family("F", "H", "W", *more, wedding="4 MAY 1725"), family("G", "H2", "W2", wedding=second))
        item = one(couples("4 MAY 1735"), "copies-differ")
        self.assertEqual(item["records"], ["@H@", "@W@", "@H2@", "@W2@", "@F@", "@G@"])
        self.assertIn("another year of the wedding (4 MAY 1725 and 4 MAY 1735)", item["message"])
        self.assertNotIn("copies-differ", found(couples("7 JUN 1725")))
        self.assertNotIn("copies-differ", found(couples("4 MAY 1755", "H2")))  # a son with the name of his father

    def test_one_wedding_day_and_two_wives(self) -> None:
        def weddings(second_wife: str, second_day: str = "4 MAY 1725", *parents: str) -> dict:
            return check(
                *COUPLE, family("F", "H", "W", wedding="4 MAY 1725"), person("H2", "Anselmo /Ventoinha/", "M"), person("W2", second_wife, "F"),
                family("G", "H2", "W2", wedding=second_day), *parents,
            )
        item = one(weddings("Zita /Cotovia/"), "one-wedding-two-partners")
        self.assertEqual((item["level"], item["records"]), ("review", ["@H@", "@H2@", "@W@", "@W2@", "@F@", "@G@"]))
        self.assertIn("one wedding day (4 MAY 1725). The husband has the same name in each family", item["message"])
        self.assertIn("the wife has not (@W@ Quitéria Papoila and @W2@ Zita Cotovia)", item["message"])
        self.assertNotIn("one-wedding-two-partners", found(weddings("Quiteria Rosa /Cotovia/")))
        self.assertNotIn("one-wedding-two-partners", found(weddings("Zita /Cotovia/", "5 MAY 1725")))
        fathers = person("X", "Rui /Ventoinha/", "M"), family("K", "X", "", "H"), person("Y", "Gil /Ventoinha/", "M"), family("L", "Y", "", "H2")
        self.assertNotIn("one-wedding-two-partners", found(weddings("Zita /Cotovia/", "4 MAY 1725", *fathers)))  # two grooms of one name
        one_man = check(*COUPLE, person("V", "Zita /Cotovia/", "F"), family("F", "H", "W", wedding="4 MAY 1725"), family("G", "H", "V", wedding="4 MAY 1725"))
        self.assertEqual(one(one_man, "one-wedding-two-partners")["records"], ["@H@", "@W@", "@V@", "@F@", "@G@"])

    def test_a_son_with_the_wedding_day_of_his_father_is_left_to_the_older_test(self) -> None:
        report = check(
            *COUPLE, person("B", "Anselmo /Ventoinha/", "M"), person("V", "Zita /Cotovia/", "F"),
            family("F", "H", "W", "B", wedding="4 MAY 1725"), family("G", "B", "V", wedding="4 MAY 1725"),
        )
        self.assertIn("wedding-date-copied", found(report))
        self.assertNotIn("one-wedding-two-partners", found(report))


class RecordTests(unittest.TestCase):
    """What the reader of a tree takes from one record."""

    def test_names_that_stand_below_a_name(self) -> None:
        lines = ("+1 NAME Lia /Melro/", "+2 NPFX Dona", "+2 SOUR Rui Gaio", "+3 PAGE Ivo Gaio", "+2 NOTE Ana Pisco", "+2 _MARNM Tordo", "+2 ROMN Leah Magpie", "+3 GIVN Leah", "+3 NOTE Eva Pisco", "+2 TYPE Birth", "+1 _AKA Lili", "+1 OCCU Miller")
        tree = gm.parse_tree(gedcom(person("A", "Lia /Melro/", "F", *lines)))
        self.assertEqual(tree.people["@A@"].other_names, [("_MARNM", "Tordo"), ("ROMN", "Leah Magpie"), ("GIVN", "Leah"), ("_AKA", "Lili")])

    def test_two_records_become_one(self) -> None:
        for first, second in (("F", ""), ("", "F")):
            one_line, other_line = (["+1 ASSO @C@"], []) if first else ([], ["+1 ASSO @C@"])
            tree = gm.parse_tree(gedcom(
                person("A", "Lia /Melro/", first, "+1 BIRT", "+2 PLAC Serra", "BIRT BEF 1720", "BIRT ABT 1700", *one_line), person("B", "Lia /Melro/", second, "BIRT 1701", "BIRT 3 MAR 1701", *other_line),
                person("C", "Gil /Melro/", "M"), family("F", "C", "", "A", "B")))
            gm.join_people(tree, "@A@", "@B@")
            lia = tree.people["@A@"]
            self.assertEqual((list(tree.people), lia.sex, lia.associated, tree.families["@F@"].children), (["@A@", "@C@"], "F", True, ["@A@"]))
            self.assertEqual([event.date.raw if event.date else "" for event in lia.events], ["3 MAR 1701", "ABT 1700", "1701", "BEF 1720", ""], "the most exact date comes first")

    def test_the_joined_record_is_a_child_by_birth_when_one_of_the_two_was(self) -> None:
        """Some programs say "adopted" on the card of the child, and some on the card of the family."""
        for where in ("child", "family", "both"):
            for first, second in (("birth", "birth"), ("adopted", "birth"), ("birth", "adopted"), ("adopted", "adopted"), ("", "adopted"), ("", "birth"), ("", "")):
                with self.subTest(where=where, first=first, second=second):
                    links = {pid: link for pid, link in (("A", first), ("B", second)) if link}
                    said = {pid: "child" if where == "child" or where == "both" and pid == "A" else "family" for pid in links}
                    people = [person(pid, "Lia /Melro/", "F", *(["+1 FAMC @F@", f"+2 PEDI {links[pid]}"] if said.get(pid) == "child" else [])) for pid in "AB"]
                    rows = [row for pid, link in links.items() if said[pid] == "family" for row in (f"1 CHIL @{pid}@", f"2 _FREL {link}")]
                    rows += ["1 CHIL @E@", "2 _FREL adopted"]
                    tree = gm.parse_tree(gedcom(*people, person("C", "Gil /Melro/", "M"), person("E", "Eva /Melro/", "F", "+1 FAMC @F@"), family("F", "C", "", extra=tuple(rows)), family("G", "C", "")))
                    gm.join_people(tree, "@A@", "@B@")
                    self.assertEqual([child for child in tree.families["@F@"].children if child != "@E@"], ["@A@"] if links else [])
                    self.assertEqual(tree.natural_children(tree.families["@F@"]), ["@A@"] if "birth" in links.values() else [])
                    self.assertEqual(tree.families["@G@"].special_children, set())


class NamedRelativeTests(unittest.TestCase):
    def child(self, note: str, name: str = "Tomé /Ventoinha/", sex: str = "M") -> dict:
        others = [person(f"X{i}", f"{n} /Cotovia/", s, "DEAT 1799") for i, (n, s) in enumerate((("Baltasar", "M"), ("Úrsula", "F"), ("Tecla", "F")))]
        return household(person("A", name, sex, "BIRT 1 JUN 1730", "DEAT 1790", f"+1 NOTE {note}"), *others, only=["note-parents", "note-spouse"])

    def test_parents_that_disagree_with_the_link(self) -> None:
        for note in (
            "Tomé filho legitimo de Balthazar Cotovia e de sua mulher Ursula Cotovia do lugar da Serra",
            "Thomé f.o de Balthazar Cotovia ja defunto e de sua m.er Úrsula",
            "Son of Baltasar Cotovia of Serra and Úrsula Cotovia.",
            "Pais: Baltasar Cotovia, Úrsula Cotovia (nascida Melro)",
        ):
            with self.subTest(note=note):
                item = one(self.child(note), "note-parents")
                self.assertEqual((item["level"], item["records"]), ("review", ["@A@", "@H@", "@W@"]))

    def test_text_from_a_website_is_split_into_lines(self) -> None:
        for note in (
            "Pai: Baltasar Cotovia<br>Mãe: Úrsula Cotovia<br/>Fonte: um livro",
            "&lt;p&gt;Father: Baltasar Cotovia&lt;/p&gt;&lt;p&gt;Mother: &lt;b&gt;Úrsula&lt;/b&gt; Cotovia&lt;/p&gt;",
            "Parents: Baltasar Cotovia, &amp;Uacute;rsula Cotovia&lt;br&gt;Sex: Male",
            "Parentſ: Baltasar Cotovia, Úrsula Cotovia",
        ):
            with self.subTest(note=note):
                item = one(self.child(note), "note-parents")
                self.assertEqual(item["records"], ["@A@", "@H@", "@W@"])

    def test_one_matching_parent_does_not_clear_the_other(self) -> None:
        for note, linked in (("Tomé filho de Anselmo Ventoinha e de Úrsula Cotovia", "@W@"), ("Pai: Baltasar Cotovia<br>Mãe: Quitéria Papoila", "@H@")):
            with self.subTest(note=note):
                self.assertEqual(one(self.child(note), "note-parents")["records"], ["@A@", linked])

    def test_text_about_a_namesake_is_not_used(self) -> None:
        for note, name in (
            ("Tomé Baltasar Ventoinha, filho de Baltasar Cotovia e de Úrsula Cotovia", "Rui Tomé /Ventoinha/"),
            ("Tomé Lagarto, filho de Baltasar Cotovia e de Úrsula Cotovia", "Tomé /Ventoinha/"),
        ):
            with self.subTest(name=name):
                self.assertEqual(found(self.child(note, name)), set())
        self.assertIn("note-parents", found(self.child("Tomé Ventoinha, filho de Baltasar Cotovia e de Úrsula Cotovia", "Tomé Rui /Ventoinha/")))

    def test_parents_that_agree_or_belong_to_somebody_else(self) -> None:
        for note in (
            "Tomé filho de Ancelmo Ventoinha e de sua mulher Quiteria Papoila",
            "Sponsors: Baltasar and Tecla, daughter of Baltasar Cotovia and Úrsula.",
            "He is not the son of Baltasar Cotovia and Úrsula Cotovia.",
            "Avós paternos: Baltasar Cotovia, filho de Baltasar e de Tecla",
            "Úrsula, filha de Baltasar Cotovia e de Tecla",
        ):
            with self.subTest(note=note):
                self.assertEqual(found(self.child(note)), set())

    def test_words_that_are_no_name_and_words_taken_back(self) -> None:
        for note in (
            "Tomé filho de Anselmo Ventoinha e de Sua Mulher",
            "Tomé filho de Anselmo Ventoinha e de s.a m.er",
            "Son of Anselmo Ventoinha and His Wife",
            "Tomé filho de Anselmo Ventoinha e de sua m.er Ursula digo Quiteria Papoila",
        ):
            with self.subTest(note=note):
                self.assertEqual(found(self.child(note)), set())
        self.assertEqual(one(self.child("Tomé filho de Baltasar Cotovia e de Sua Mulher"), "note-parents")["records"], ["@A@", "@H@"])

    def test_a_bracket_tells_of_the_person_before_it(self) -> None:
        for note in (
            "Son of Anselmo Ventoinha (b. 1700; son of Baltasar Cotovia & Úrsula Cotovia)",
            "Tomé, son of Anselmo Ventoinha (born 3 Feb 1700. Son of Baltasar Cotovia and Úrsula Cotovia) and Quitéria Papoila",
        ):
            with self.subTest(note=note):
                self.assertEqual(found(self.child(note)), set())
        for note in ("(Son of Baltasar Cotovia and Úrsula Cotovia)", "Born at Serra (a farm). Son of Baltasar Cotovia and Úrsula Cotovia"):
            with self.subTest(note=note):
                self.assertEqual(one(self.child(note), "note-parents")["records"], ["@A@", "@H@", "@W@"])

    def test_a_source_about_the_father_of_the_same_name(self) -> None:
        """A wedding act of the father stands on the page of his child, who has only a first name there."""
        source = "0 @S1@ SOUR\n1 TITL Wedding of Anselmo Ventoinha, son of Baltasar Cotovia and Úrsula Cotovia"

        def report(name: str) -> dict:
            return household(
                person("A", name, "M", "BIRT 1730", "+2 SOUR @S1@", "DEAT 1790"), person("X1", "Baltasar /Cotovia/", "M", "DEAT 1799"),
                person("X2", "Úrsula /Cotovia/", "F", "DEAT 1799"), source, only=["note-parents"])
        self.assertEqual(found(report("Anselmo //")), set())
        self.assertEqual(one(report("Anselmo /Ventoinha/"), "note-parents")["records"], ["@A@", "@H@", "@W@"])

    def test_spouse_that_disagrees_with_the_link(self) -> None:
        def husband(note: str) -> dict:
            wives = person("X", "Tecla /Cotovia/", "F", "DEAT 1799")
            return check(COUPLE[0] + f"\n1 NOTE {note}", COUPLE[1], wives, family("F", "H", "W"), only=["note-spouse"])
        for note in ("Casou em 4 de maio de 1725, folha 107, com Tecla Cotovia", "Anselmo Ventoinha casado com Tecla Cotovia", "Husband of Tecla Cotovia."):
            with self.subTest(note=note):
                self.assertEqual(one(husband(note), "note-spouse")["records"], ["@H@", "@W@"])
        self.assertEqual(found(husband("Anselmo Ventoinha viúvo que ficou de Quitéria Papoila")), set())

    def test_the_title_of_a_cited_source_counts_too(self) -> None:
        report = check(
            *COUPLE, person("X1", "Baltasar /Cotovia/", "M", "DEAT 1799"), person("X2", "Úrsula /Cotovia/", "F", "DEAT 1799"),
            person("A", "Rosa /Ventoinha/", "F", "BIRT 1730", "+2 SOUR @S1@", "DEAT 1790"), family("F", "H", "W", "A"),
            "0 @S1@ SOUR\n1 TITL Baptism of Rosa, daughter of Baltasar Cotovia and Úrsula Cotovia", only=["note-parents"],
        )
        self.assertIn("father Baltasar Cotovia", one(report, "note-parents")["message"])

    def test_the_parents_in_a_note_can_be_living(self) -> None:
        for born, died, hidden in ((1730, 1790, False), (1925, 1927, False), (1931, 1933, True), (1990, 1991, True)):
            with self.subTest(born=born):
                text = one(self.young(born, died, "son of Baltasar Cotovia"), "note-parents")["message"]
                (self.assertNotIn if hidden else self.assertIn)("Cotovia", text)
                self.assertIn("names somebody else, but the tree links @H@" if hidden else "names father Baltasar Cotovia, but the tree links @H@", text)
        namesake = self.young(1730, 1790, "son of Baltasar Cotovia", person("L", "Baltasar /Cotovia/", "M", "BIRT 1977"))
        self.assertIn("names somebody else, but", one(namesake, "note-parents")["message"])
        self.assertNotIn("Cotovia", json.dumps(namesake))
        one_of_two = check(
            *COUPLE, person("L", "Baltasar /Cotovia/", "M", "BIRT 1977"), person("X", "Úrsula /Cotovia/", "F", "DEAT 1799"),
            person("A", "Rosa /Ventoinha/", "F", "BIRT 1730", "DEAT 1790", "+1 NOTE daughter of Baltasar Cotovia and Úrsula Cotovia"), family("F", "H", "W", "A"), only=["note-parents"])
        self.assertIn("names somebody else, but", one(one_of_two, "note-parents")["message"])
        self.assertNotIn("Cotovia", json.dumps(one_of_two))

    def test_the_words_of_a_note_name_nobody_who_may_be_living(self) -> None:
        for name, words in (("Lia Pisco", "(these words may name somebody who is living. Read them in the tree)"), ("Ana Pisco", "as Ana Pisco found")):
            with self.subTest(name=name):
                rui = person("A", "Rui /Ventoinha/", "M", "BIRT 3 MAY 1730", "DEAT 1790", f"+1 NOTE Rui was born on 4 May 1730, not 3 May 1730, as {name} found.")
                report = check(rui, person("L", "Lia /Pisco/", "F", "BIRT 17 SEP 1977"), only=["given-up-date"])
                self.assertIn(words, one(report, "given-up-date")["message"])
                self.assertNotIn("Lia", json.dumps(report))

    def young(self, born: int, died: int, note: str, *more: str) -> dict:
        father, child = person("H", "Gaspar /Ventoinha/", "M", f"BIRT {born - 30}", f"DEAT {born + 1}"), person("A", "Rui /Ventoinha/", "M", f"BIRT {born}", f"DEAT {died}", f"+1 NOTE {note}")
        return check(father, child, family("F", "H", "", "A"), person("X", "Baltasar /Melro/", "M", "DEAT 1799"), *more, only=["note-parents"])

    def test_a_note_record_at_the_end_of_the_file_counts_too(self) -> None:
        def report(link: str, *records: str) -> dict:
            return check(
                *COUPLE, person("X1", "Baltasar /Cotovia/", "M", "DEAT 1799"), person("X2", "Úrsula /Cotovia/", "F", "DEAT 1799"),
                person("A", "Rosa /Ventoinha/", "F", "BIRT 1730", link, "DEAT 1790"), family("F", "H", "W", "A"), *records, only=["note-parents"],
            )
        note = "0 @N1@ NOTE Pai: Baltasar Cotovia<br>Mãe: Úrsula Cotovia"
        self.assertIn("note-parents", found(report("+1 NOTE @N1@", note)))
        self.assertIn("note-parents", found(report("+1 SOUR @S1@", "0 @S1@ SOUR\n1 NOTE @N1@", note)))

    def test_a_quotation_that_ends_inside_a_name_gives_nothing_away(self) -> None:
        """The answer shows a few words before the phrase. The cut can fall between "Lia" and "Graça", and "Graça says" alone is no name for the search."""
        lia, hidden = person("L", "Lia /Graça/", "F", "BIRT 1977"), 0
        for length in range(60):
            note = f"Lia Graça has it {'so ' * 20}"[:17 + length] + ". Tomé, son of Gil Cotovia"
            tome = person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1730", "DEAT 1790", f"+1 NOTE {note}")
            message = one(household(tome, person("X", "Gil /Cotovia/", "M", "DEAT 1799"), lia), "note-parents")["message"]
            self.assertNotRegex(message, "Lia|Graça")
            hidden += "these words may name somebody who is living" in message
        self.assertGreater(hidden, 20)

    def test_a_short_word_before_a_full_stop_may_be_a_short_form(self) -> None:
        for word, short in (("Ant.", True), ("Franc.co", True), ("Mael", True), ("Manel", False), ("Migues", False), ("Ventoinha", False)):
            self.assertEqual(gm.is_short_form(word), short, word)
        self.assertEqual(nr.statements("Son of Bal. Cotovia. Gil came too")[0].names, (("parent", "Bal. Cotovia"),))  # no table knows "Bal."
        self.assertEqual(nr.statements("Son of Balt. Gil Cotovia came too")[0].names, (("parent", "Balt"),))
        self.assertEqual(nr.statements("The act names Rosa Cotovia Ant., daughter of Gil Melro")[0].subject, "Rosa Cotovia Ant")

    def test_a_quotation_begins_a_few_words_before_the_phrase(self) -> None:
        quote = nr.statements("An act of the year 1730, on the left page, names Rosa, daughter of Gil Melro and Zita. She had two brothers")[0].quote
        self.assertEqual((quote, quote.whole[:10]), ("on the left page, names Rosa, daughter of Gil Melro and Zita.", "An act of "))
        self.assertIn("two brothers", quote.whole)
        self.assertEqual(nr.statements("Rosa, daughter of Gil Melro and Zita")[0].quote, "Rosa, daughter of Gil Melro and Zita")

    def test_the_subject_is_the_name_before_the_phrase(self) -> None:
        statement = nr.statements("Baptism of Rosa, daughter of Baltasar Cotovia and Úrsula")[0]
        self.assertEqual((statement.subject, statement.names), ("Rosa", (("father", "Baltasar Cotovia"), ("mother", "Úrsula"))))

    def test_a_name_ends_with_its_sentence(self) -> None:
        for note, *names in (
            ("Widower of Tecla Cotovia. He came from Serra.", "Tecla Cotovia"), ("Son of Baltasar Cotovia. The bride was Rosa and Gil came too.", "Baltasar Cotovia"),
            ("filho de Baltasar Cotovia e de Úrsula Melro. Avós paternos: Gil e Rosa", "Baltasar Cotovia", "Úrsula Melro"), ("Son of Gil Ant.a. Padrinhos: Rui e Rosa", "Gil Ant.a"),
            ("Son of Baltasar Cotovia. Rosa Papoila came too.", "Baltasar Cotovia"), ("Pais: Baltasar Cotovia, Úrsula Melro. Padrinhos: Gil, Rosa", "Baltasar Cotovia", "Úrsula Melro"),
            ("Pai: Baltasar Cotovia. Mãe: Úrsula", "Baltasar Cotovia"),
            # These full stops belong to short forms and titles.
            ("Son of Franc. Ant.o Cotovia and M.a Marq. Melro", "Franc. Ant.o Cotovia", "M.a Marq. Melro"), ("Son of Padre. Gil Cotovia", "Padre. Gil Cotovia"), ("Widow of Rui S. José", "Rui S. José"),
        ):
            with self.subTest(note=note):
                self.assertEqual([[name for _, name in statement.names] for statement in nr.statements(note)], [names])

    def test_the_first_name_of_a_sentence_is_its_subject(self) -> None:
        for note, subject in (
            ("The witness was Gil Cotovia. Rosa Papoila, daughter of Baltasar Melro", "Rosa Papoila"), ("The act names Gil Ant. Cotovia, son of Baltasar Melro", "Gil Ant. Cotovia"),
            ("The witness was Gil Cotovia. Son of Baltasar Melro", ""), ("Godparents: Gil and Rosa. Rui Cotovia, son of Baltasar Melro", "Rui Cotovia"),
        ):
            with self.subTest(note=note):
                self.assertEqual([statement.subject for statement in nr.statements(note)], [subject])


def source(xref: str, title: str) -> str:
    return f"0 @{xref}@ SOUR\n1 TITL {title}"


def many(name: str, sex: str, number: int = 12) -> list[str]:
    """People who show to which sex their first name belongs in this tree."""
    return [person(f"N{sex}{n}", name, sex, "DEAT 1770") for n in range(number)]


class NameAndFieldTests(unittest.TestCase):
    def test_a_first_name_of_the_other_sex(self) -> None:
        item = one(check(*many("Rosa /Melro/", "F"), person("A", "Rosa /Papoila/", "M", "DEAT 1770")), "name-and-sex")
        self.assertEqual((item["level"], item["records"]), ("review", ["@A@"]))
        self.assertIn("@A@ Rosa Papoila is recorded as a man, but in this tree the first name nearly always belongs to a woman.", item["message"])
        self.assertNotIn("name-and-sex", found(check(*many("Rosa /Melro/", "F", 5), person("A", "Rosa /Papoila/", "M"))))
        self.assertNotIn("name-and-sex", found(check(*many("Rosa /Melro/", "F"), person("A", "Rosa /Papoila/", "U"))))

    def test_a_rare_first_name_and_a_card_without_a_family_name_count_too(self) -> None:
        self.assertIn("name-and-sex", found(check(*many("Rosa /Melro/", "F", 6), person("A", "Rosa /Papoila/", "M"))))
        self.assertEqual(one(check(*many("Rosa /Melro/", "F", 6), person("A", "Rosa //", "M", "DEAT 1770")), "name-and-sex")["records"], ["@A@"])
        for name in ("Incógnito /Papoila/", "N /Papoila/", "Unknown //"):
            with self.subTest(name=name):
                self.assertNotIn("name-and-sex", found(check(*many(name, "F", 6), person("A", name, "M", "DEAT 1770"))))

    def test_a_word_that_may_be_no_first_name_is_not_judged(self) -> None:
        """Each of these was a false alarm: a surname alone, a surname written first, and names that belong to both sexes."""
        for usual, name in (("Melro", "Melro"), ("Melro //", "Melro //"), ("Generation 5", "Generation 6"), ("Chan Tai Man", "Chan Mei Ling"), ("João /Melro/", "Joan /Hill/"), ("Andrea /Meise/", "Andrea /Rossi/")):
            with self.subTest(name):
                self.assertNotIn("name-and-sex", found(check(*many(usual, "M", 6), person("A", name, "F", "DEAT 1770"))))
        self.assertIn("name-and-sex", found(check(*many("Rosa /Melro/", "F", 6), person("A", "Rosa", "M", "DEAT 1770"))))

    def test_husband_and_wife_in_the_wrong_places_give_one_finding(self) -> None:
        couple = person("A", "Rosa /Papoila/", "M", "DEAT 1770"), person("B", "Ivo /Cotovia/", "F", "DEAT 1771"), family("F", "A", "B")
        item = one(check(*many("Rosa /Melro/", "F"), *many("Ivo /Melro/", "M"), *couple), "name-and-sex")
        self.assertEqual(item["records"], ["@A@", "@B@", "@F@"])
        self.assertIn("Husband and wife have probably changed places. Correct both.", item["message"])

    def noted(self, note: str, *more: str) -> dict:
        """A note on Tomé. The tree also has Rosa (B) and her husband Ivo (C)."""
        rest = person("B", "Rosa /Papoila/", "F", "DEAT 1770"), person("C", "Ivo /Melro/", "M", "DEAT 1771"), family("F", "C", "B")
        return check(person("A", "Tomé /Ventoinha/", "M", "DEAT 1772", f"+1 NOTE {note}"), *rest, *more)

    def test_a_number_beside_the_name_of_somebody_else(self) -> None:
        for note in ("Godparent: @C@ Rosa Papoila.", "Godparent: Rosa Papoila (@C@).", "@C@ Rosa Papoila & @B@ Rosa Papoila"):
            with self.subTest(note):
                item = one(self.noted(note), "number-and-name")
                self.assertEqual((item["level"], item["records"]), ("review", ["@C@", "@A@"]))
                self.assertIn('The text in @A@ calls @C@ "Rosa Papoila", but this record is @C@ Ivo Melro.', item["message"])
                self.assertIn("Correct the text.", item["message"])

    def test_a_number_that_belongs_to_the_name_or_to_a_relative(self) -> None:
        for note in (
            "@C@ Ivo Melro", "Ivo José Melro (@C@)", "Yvo Melro (@C@)", "@C@, Rosa Papoila", "@C@ Rosa Papoila x Ivo Melro", "@C@ Rosa Papoila and Ivo Melro",
            "Rosa Papoila x Tecla Papoila (@C@)", "widower of Rosa Papoila (@C@)", "filho de Rosa Papoila (@C@)", "@F@ Rosa Papoila", "@C@ Notary Papers",
        ):
            with self.subTest(note):
                self.assertNotIn("number-and-name", found(self.noted(note)))

    def test_a_number_without_a_record_is_only_advice(self) -> None:
        item = one(self.noted("Godparent: @C9@ Rosa Papoila.", person("C1", "Gil /Melro/", "M")), "number-and-name")
        self.assertEqual((item["level"], item["records"]), ("advice", ["@A@"]))
        self.assertIn('@C9@ ("Rosa Papoila") in @A@ is no record of this tree. Write the number that this person has now.', item["message"])
        self.assertNotIn("number-and-name", found(self.noted("Read in @C9@ Rosa Papoila.", person("C1", "Gil /Melro/", "M"), source("C9", "Letters"))))

    def test_the_name_of_a_living_person_in_a_note_is_not_repeated(self) -> None:
        living = person("L", "Zulmira /Cotovia/", "F", "BIRT 3 MAY 1971")
        for note in ("Told by @C@ Zulmira Cotovia.", "Told by @L@ Rosa Papoila."):
            with self.subTest(note):
                item = one(self.noted(note, living), "number-and-name")
                self.assertIn("another name", item["message"])
                self.assertNotIn("Zulmira", item["message"])

    def test_a_living_person_is_not_named_by_part_of_the_name_either(self) -> None:
        """The note leaves out a middle name, or uses the name that she got by her marriage."""
        living = person("L", "Zulmira Graça /Cotovia/", "F", "+1 NAME Zulmira Graça /Cotovia/", "+2 _MARNM Tordo", "BIRT 3 MAY 1971")
        for note in ("Told by @C@ Zulmira Cotovia.", "Told by @C@ Zulmira Tordo.", "Told by @C@ Zulmira Graça."):
            with self.subTest(note):
                message = one(self.noted(note, living), "number-and-name")["message"]
                self.assertIn("The text in @A@ calls @C@ another name, but this record is @C@ Ivo Melro.", message)
                self.assertNotIn("Zulmira", message)

    def test_a_name_that_stands_in_another_field_fits_too(self) -> None:
        def told(line: str) -> bool:
            tecla = person("P", "Tecla /Tordo/", "F", "+1 NAME Tecla /Tordo/", line, "DEAT 1770")
            return "number-and-name" in found(self.noted("Godparent: @P@ Rosa Melro.", tecla))

        for line in ("+2 _MARNM Rosa Melro", "+2 _AKA Rosa Melro", "+2 NICK Roza", "+1 ALIA Rosa Melro", "+1 NAME Rosa /Melro/"):
            self.assertFalse(told(line), line)
        for line in ("+2 SURN Melro", "+2 _MARNM Melro", "+2 _PREVIOUS_NAME Rosa Melro"):  # a surname says nothing, and a name that was given up is an old mistake
            self.assertTrue(told(line), line)

    def named(self, name: str, line: str) -> dict:
        return check(person("A", name, "M", *[f"+{line}"] * bool(line), "DEAT 1770"))

    def test_a_word_for_a_relative_in_a_name(self) -> None:
        for name, line, word in (
            ("Tomé /Ventoinha/", "2 NSFX (8º avô)", "8º avô"), ("Tomé /Ventoinha/", "2 NSFX Tetravô", "tetravô"), ("Tomé /Ventoinha/", "2 NSFX great-grandfather", "great-grandfather"),
            ("Tomé /Ventoinha/", "2 NSFX tio", "tio"), ("Rosa", "2 _MARNM 2ª esposa", "esposa"), ("Aunt Rosa /Papoila/", "", "aunt"), ("(Pai de Ivo) /Melro/", "", "pai"),
            ("Mãe de Ivo Melro", "", "mãe"), ("Rosa /Papoila/ (tia)", "", "tia"),
        ):
            with self.subTest(f"{name} {line}"):
                item = one(self.named(name, line), "relative-word-in-name")
                self.assertEqual(item["level"], "advice")
                self.assertIn(f'the name holds "{word}". That says only what this person is to somebody else. Move it to a note.', item["message"])

    def test_a_real_name_that_looks_like_a_word_for_a_relative(self) -> None:
        for name, line in (
            ("Nora /Primo/", ""), ("Daisy Mae /Cousin/", ""), ("Tia /Melro/", ""), ("Ivo /Cotovia/", "2 NPFX Father"), ("Ivo /Melro/", "2 NSFX Sobrinho"),
            ("Ivo /Neto/", "2 NSFX Filho"), ("Ivo /Melro/", "2 SOUR Letter of his aunt"), ("Mãe Incógnita", ""),
        ):
            with self.subTest(f"{name} {line}"):
                self.assertNotIn("relative-word-in-name", found(self.named(name, line)))

    def test_a_source_in_the_wrong_field(self) -> None:
        for line in ("2 CAUS CNT14-003-0007_m0012.tif", "2 PLAC Vila Nova, fls. 80", "2 PLAC PT/ABC/CNT14/3/7", "2 PLAC https://example.org/page", "2 CAUS p. 387"):
            with self.subTest(line):
                item = one(self.named("Tomé /Ventoinha/", line), "junk-in-field")
                self.assertEqual(item["level"], "advice")
                self.assertIn(f'@A@ Tomé Ventoinha: {line[2:6]} ("{line[7:]}") holds a file name, a web address, a shelf code or a page number.', item["message"])
        for line in (
            "2 PLAC Rua 5 de Maio, 12", "2 PLAC London SW1A 1AA", "2 PLAC Section F 12, New Cemetery", "2 CAUS Febre", "2 AGE 3m 12d", "1 OCCU Soldier, R.I. 15",
            "2 SOUR CNT14/3/7, f. 80", "2 NOTE See scan.jpg", "1 OBJE\n2 TITL scan.jpg",
        ):
            with self.subTest(line):
                self.assertNotIn("junk-in-field", found(self.named("Tomé /Ventoinha/", line)))
        living = check(person("A", "Hélder /Ventoinha/", "M", "BIRT 1971", "+2 PLAC Vila Nova, fls. 80"))
        self.assertNotIn("Vila Nova", one(living, "junk-in-field")["message"])

    def test_two_brothers_with_a_wife_of_one_name(self) -> None:
        def brothers(first: str, second: str, wife: str = "Zita /Melro/") -> dict:
            return household(
                person("A", "Tomé /Ventoinha/", "M", *first.split("; ")), person("B", "Tomé Rui /Ventoinha/", "M", *second.split("; ")), person("V", "Zita /Melro/", "F"), person("V2", wife, "F"),
                family("G", "A", "V", wedding="7 JAN 1755"), family("K", "B", "V2", wedding="9 FEB 1759"),
            )
        item = one(brothers("BIRT 3 APR 1730", "OCCU 1760"), "duplicate-person")
        self.assertEqual(item["records"], ["@A@", "@B@"])
        self.assertIn("they share the name and the parents, with a husband or wife of one name. Never merge automatically.", item["message"])
        self.assertNotIn("duplicate-person", found(brothers("BIRT 3 APR 1730", "OCCU 1760", "Tecla /Melro/")))
        self.assertNotIn("duplicate-person", found(brothers("BIRT 3 APR 1730; DEAT 5 MAY 1756", "BIRT 9 AUG 1756")))


class CitedActTests(unittest.TestCase):
    def test_days_in_free_text(self) -> None:
        may = (1750, 5, 3)
        for text, days in {
            "Baptism of Rosa, 3 May 1750": {may}, "3.º de maio de 1750": {may}, "3rd of May, 1750": {may}, "May 3, 1750": {may}, "1750-05-03": {may}, "3-MAY-1750, page of 3 May": {may},
            "3/5/1750": {may, (1750, 3, 5)}, "27 and 30 March 1750": {(1750, 3, 27), (1750, 3, 30)}, "27 March and 3 May 1750": {(0, 3, 27), may},
            "11 February 1731/32": {(1731, 2, 11), (1732, 2, 11)}, "page 12, May 1750": set(), "CNT14/3/1750": set(), "Book 3 of 1750": set(), "32 May 1750": set(),
        }.items():
            with self.subTest(text):
                self.assertEqual(tf.exact_days(text), days)
        for text, days in {
            "Rosa was baptized on 3 May 1750, born 1 May 1750": {may}, "Baptizada a 3 de maio de 1750": {may}, "Baptised at home, 3 May 1750": set(), "born 3 May 1750": set(),
        }.items():
            with self.subTest(text):
                self.assertEqual(tf.baptism_days(text), days)

    def born(self, *facts: str, title: str = "Baptism of Tomé, 1 June 1726, CNT14/3/7, m0012") -> dict:
        return check(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "+2 SOUR @S1@", "DEAT 1770", *facts), source("S1", title))

    def test_a_birth_with_the_day_of_the_cited_baptism(self) -> None:
        item = one(self.born(), "birth-from-baptism")
        self.assertEqual((item["level"], item["records"]), ("review", ["@A@"]))
        self.assertIn("@A@ Tomé Ventoinha: the birth has the day of the baptism in its source @S1@ (1 JUN 1726). Read the act for the day of birth", item["message"])
        noted = self.born("+1 NOTE Tomé was baptized on 1 June 1726 in Vila Nova.", title="Letter")
        self.assertIn("the birth has the day of the baptism in its note (1 JUN 1726)", one(noted, "birth-from-baptism")["message"])

    def test_a_birth_that_the_baptism_supports(self) -> None:
        for title, *facts in (
            ("Baptism of Tomé, 9 June 1726",), ("Birth and baptism of Tomé, 1 June 1726",), ("Letter of 1 June 1726",),
            ("Baptism of Tomé, 1 June 1726", "+1 NOTE He was born and baptized on 1 June 1726."), ("Baptism of Tomé, 1 June 1726", "+1 NOTE Nasceu e foi baptizado a 1 de junho de 1726."),
            ("Baptism of Tomé, 1 June 1726", "BAPM 1 JUN 1726"), ("Baptism of Tomé, 1 June 1726", "BAPM 9 JUN 1726"),
        ):
            with self.subTest(title=title, facts=facts):
                self.assertNotIn("birth-from-baptism", found(self.born(*facts, title=title)))
        self.assertIn("birth-is-baptism", found(self.born("BAPM 1 JUN 1726")))

    def test_the_title_of_a_source_has_another_date(self) -> None:
        def baptised(*titles: str) -> dict:
            cited = [f"+2 SOUR @S{n}@" for n in range(len(titles))]
            return check(person("A", "Tomé /Ventoinha/", "M", "BAPM 3 MAY 1750", *cited, "DEAT 1770"), *(source(f"S{n}", title) for n, title in enumerate(titles)))
        item = one(baptised("Baptism of Thomé, 3 March 1750"), "title-date")
        self.assertEqual((item["level"], item["records"]), ("review", ["@A@"]))
        self.assertIn("The baptism of @A@ Tomé Ventoinha and the title of its source @S0@ have another month (3 MAY 1750 and 3 MAR 1750).", item["message"])
        self.assertIn("Open the page and correct what is wrong: the date, the title or the source.", item["message"])
        for titles in (
            ("Baptism of Tomé, 3 May 1750",), ("Baptism of Tomé, 3 March 1750", "Tomé, baptised 3 May 1750"), ("Baptism of Rosa, 3 March 1750",), ("Baptisms, 3 March 1750",),
            ("Burial of Tomé, 3 March 1750",), ("Birth and baptism of Tomé, 3 March 1750",), ("Baptism of Tomé, 9 March 1750",), ("Baptism of Tomé, 3 and 30 March 1750",),
            ("Baptism of Tomé, 3 March 1750", "Baptisms 1750, no. 24, 3 May"), ("Baptism of Tomé, 1750, no. 24, 3 March",), ("Baptism of Tomé, 3/4/1750",),
        ):
            with self.subTest(titles):
                self.assertNotIn("title-date", found(baptised(*titles)))

    def test_the_title_of_a_wedding_needs_both_names_and_a_newspaper_comes_later(self) -> None:
        def wed(title: str) -> dict:
            return check(*COUPLE, family("F", "H", "W", wedding="4 MAY 1725", extra=("2 SOUR @S1@",)), source("S1", title))
        self.assertIn("have another year (4 MAY 1725 and 4 MAY 1735)", one(wed("Marriage of Anselmo and Quitéria, 4 May 1735"), "title-date")["message"])
        self.assertNotIn("title-date", found(wed("Marriage of Anselmo and Zita, 4 May 1735")))
        def died(title: str) -> dict:
            return check(person("A", "Tomé /Ventoinha/", "M", "DEAT 3 MAY 1905", "+2 SOUR @S1@"), source("S1", title))
        self.assertNotIn("title-date", found(died("The Village News, 5 May 1905, death of Tomé Ventoinha")))
        self.assertIn("title-date", found(died("Death of Tomé Ventoinha, 1 May 1905")))

    def test_a_child_that_married_too_soon_after_the_parents(self) -> None:
        def grown(day: str, *facts: str, first: str = "4 MAY 1725") -> dict:
            return check(*COUPLE, person("A", "Tomé /Ventoinha/", "M", *facts), person("V", "Zita /Melro/", "F"), family("F", "H", "W", "A", wedding=first), family("G", "A", "V", wedding=day))
        item = one(grown("4 MAY 1737"), "generation-gap")
        self.assertEqual((item["level"], item["records"]), ("review", ["@A@", "@H@", "@W@", "@F@"]))
        self.assertIn("married only 12 years after the wedding of the parents @H@ Anselmo Ventoinha and @W@ Quitéria Papoila (4 MAY 1737 and 4 MAY 1725).", item["message"])
        self.assertIn("married before the wedding of the parents", one(grown("4 MAY 1720"), "generation-gap")["message"])
        self.assertIn("married only 1 year after", one(grown("9 JUN 1726"), "generation-gap")["message"])
        son, wives = person("A", "Tomé /Ventoinha/", "M"), (person("V", "Zita /Melro/", "F"), person("X", "Rosa /Pisco/", "F"))
        twice = check(*COUPLE, son, *wives, family("F", "H", "W", "A", wedding="4 MAY 1725"), family("G", "A", "X", wedding="4 MAY 1750"), family("K", "A", "V", wedding="4 MAY 1737"))
        self.assertIn("married only 12 years after", one(twice, "generation-gap")["message"])  # the first wedding counts, whatever the order in the file
        for day in ("4 MAY 1745", "ABT 1737", "BEF 1737", "1741"):
            with self.subTest(day):
                self.assertNotIn("generation-gap", found(grown(day)))
        for first in ("ABT 1725", "AFT 1725", "BEF 1725"):
            with self.subTest(first=first):
                self.assertNotIn("generation-gap", found(grown("4 MAY 1737", first=first)))
        for facts, other in ((("BIRT 3 MAR 1715",), "born-before-wedding"), (("BIRT 3 MAR 1726",), "marriage-age")):
            with self.subTest(other):
                report = grown("4 MAY 1737", *facts)
                self.assertIn(other, found(report))
                self.assertNotIn("generation-gap", found(report))
        late = one(grown("9 JUN 1772"), "generation-gap")
        self.assertEqual((late["level"], late["records"]), ("advice", ["@A@", "@H@", "@W@", "@F@"]))
        self.assertIn("@A@ Tomé Ventoinha has no exact birth date and married 47 years after the wedding of the parents", late["message"])
        self.assertIn("Is a generation missing, or was this a second wedding?", late["message"])
        self.assertIn("generation-gap", found(grown("9 JUN 1772", "BIRT ABT 1740")))
        for day, *facts in (("9 APR 1770",), ("9 JUN 1772", "BAPM 3 MAY 1740"), ("9 JUN 1772", "BIRT 3 MAY 1740")):
            with self.subTest(day=day, facts=facts):
                self.assertNotIn("generation-gap", found(grown(day, *facts)))
        very_late = grown("9 JUN 1772", "BIRT 1757")
        self.assertIn("born-long-after-wedding", found(very_late))
        self.assertNotIn("generation-gap", found(very_late))

    def test_one_act_as_two_sources(self) -> None:
        def cited(*titles: str, together: bool = False) -> dict:
            links = tuple(f"1 SOUR @S{n}@" for n in range(len(titles)) if together)
            owners = person("A", "Tomé /Ventoinha/", "M", "DEAT 1770"), person("B", "Rosa /Melro/", "F", "DEAT 1771"), person("C", "Ivo /Ventoinha/", "M", "DEAT 1772"), person("D", "Miguel /Ventoinha/", "M", "DEAT 1773"), family("F", "A", "B", "C", "D", extra=links)
            return check(*owners, *(source(f"S{n}", title) for n, title in enumerate(titles)))
        title = "Vila Nova, CNT14/3/7 m0012, left page, baptism of Rosa, 3 May 1750"
        for other in (
            "São Miguel de Vila Nova, CNT14-003-0007_m0012, baptism of Rosa, daughter of Tomé, 3 May 1750", "CNT14/3/7, m0012: Roza, filha de Tomé, baptizada a 3 de maio de 1750", title,
        ):
            with self.subTest(other):
                item = one(cited(title, other), "source-twice")
                self.assertEqual((item["level"], item["records"]), ("advice", []))
                self.assertIn("The titles of @S0@ and @S1@ name the same book, page, day and kind of act.", item["message"])
        for other in (
            "CNT14/3/7 m0012, baptism of Ivo, 3 May 1750", "CNT14/3/7 m0012, baptism of Ivo, son of Rosa, 3 May 1750", "CNT14/3/7 m0013, baptism of Rosa, 3 May 1750",
            "CNT14/3/8 m0012, baptism of Rosa, 3 May 1750", "CNT14/3/7 m0012, baptism of Rosa, 4 May 1750", "CNT14/3/7 m0012, burial of Rosa, 3 May 1750",
            "CNT14/3/7 m0012, baptism, 3 May 1750", "CNT14/3/7, baptism of Rosa, 3 May 1750", "CNT14/3/7 m0012, baptism of Rosa, 3 and 4 May 1750",
        ):
            with self.subTest(other):
                self.assertNotIn("source-twice", found(cited(title, other)))
        self.assertIn("source-twice", found(cited(title, "CNT14/3/7 m0012, baptism, 3 May 1750", together=True)))
        self.assertNotIn("source-twice", found(cited(title, "CNT14/3/7 m0012, baptism of Ivo, 3 May 1750", together=True)))  # twins
        born = "CNT14/3/7 m0012, baptism of Rosa on 3 May 1750, born 1 May 1750"
        self.assertIn("source-twice", found(cited(born, born)))
        three = one(cited(title, title, title), "source-twice")
        self.assertIn("@S0@, @S1@ and @S2@", three["message"])

    def test_husband_and_wife_with_a_common_ancestor(self) -> None:
        def cousins(steps: int, *extra: str, wedding: str = "4 MAY 1790") -> dict:
            """Two lines that begin with Anselmo and Quitéria. The last man of one line marries the last woman of the other."""
            out, parents = [family("F", "H", "W", "A1", "B1")], {"A": "F", "B": "F"}
            for n in range(1, steps + 1):
                for line in "AB":
                    out.append(person(f"{line}{n}", "Tomé /Ventoinha/" if line == "A" else "Rosa /Ventoinha/", "M" if line == "A" else "F", "DEAT 1800"))
                    if n < steps:
                        out.append(family(f"{line}F{n}", f"{line}{n}" if line == "A" else "", f"{line}{n}" if line == "B" else "", f"{line}{n + 1}"))
            return check(*COUPLE, *out, family("G", f"A{steps}", f"B{steps}", wedding=wedding, extra=extra), source("S1", "Wedding of Tomé and Rosa\n1 TEXT dispensados no 2.º grau"))
        item = one(cousins(2), "kin-couple")
        self.assertEqual((item["level"], item["records"]), ("advice", ["@A2@", "@B2@", "@H@", "@W@", "@G@"]))
        self.assertIn("@A2@ Tomé Ventoinha and @B2@ Rosa Ventoinha have common ancestors 2 and 2 steps up: @H@ Anselmo Ventoinha and @W@ Quitéria Papoila.", item["message"])
        self.assertIn("A silent act alone proves nothing.", item["message"])
        self.assertIn("4 and 4 steps up", one(cousins(4), "kin-couple")["message"])
        self.assertIn("kin-couple", found(cousins(2, wedding="")))
        self.assertNotIn("kin-couple", found(cousins(5)))
        self.assertNotIn("kin-couple", found(cousins(2, wedding="4 MAY 1950")))
        recent = check(
            person("H", "Rui /Melro/", "M", "BIRT 1900", "DEAT 1970"), person("A", "Gil /Melro/", "M", "BIRT 1925", "DEAT 1990"), person("B", "Inês /Melro/", "F", "BIRT 1927", "DEAT 1991"),
            person("C", "Hélder /Melro/", "M", "BIRT 1951"), person("D", "Graça /Melro/", "F", "BIRT 1953"),
            family("F", "H", "", "A", "B"), family("K", "A", "", "C"), family("L", "", "B", "D"), family("G", "C", "D"),
        )
        self.assertIn("maybe-living", found(recent))
        self.assertNotIn("kin-couple", found(recent))
        for note in ("1 NOTE Dispensados no segundo grau de consanguinidade.", "1 NOTE They were first cousins.", "1 SOUR @S1@"):
            with self.subTest(note):
                self.assertNotIn("kin-couple", found(cousins(2, note)))


class FileFaultTests(unittest.TestCase):
    """Faults of the file itself. They stand above the findings, and the exit code is 1."""

    def warnings(self, *records: str) -> list[str]:
        return check(person("A", "Tomé /Ventoinha/", "M", "DEAT 1770"), *records)["file_warnings"]

    def test_a_link_to_a_record_that_is_not_there(self) -> None:
        for lines, place in (
            ("1 BIRT\n2 SOUR @S9@", "@B@ BIRT SOUR @S9@"), ("1 NOTE @N9@", "@B@ NOTE @N9@"), ("1 OBJE @M9@", "@B@ OBJE @M9@"), ("1 ADOP\n2 FAMC @F9@", "@B@ ADOP FAMC @F9@"),
            ("1 ASSO @I9@\n2 RELA Godfather", "@B@ ASSO @I9@"), ("1 FAMC @F9@", "@B@ FAMC @F9@"),
        ):
            with self.subTest(place):
                self.assertEqual(self.warnings(f"0 @B@ INDI\n1 NAME Rosa\n{lines}"), [f"No such record in the file: {place}. Add the record, or take the link out."])

    def test_a_link_that_leads_somewhere_or_is_no_link(self) -> None:
        for lines in (
            "1 SOUR @S1@", "1 NOTE @VOID@", "1 NOTE @@B9@@ in the old numbering", "1 BIRT\n2 DATE @#DJULIAN@ 3 MAY 1750", "1 NOTE @see the letter@", "1 NOTE Rosa (@I9@)", "1 NOTE First line\n2 CONT @I9@",
        ):
            with self.subTest(lines):
                self.assertEqual(self.warnings(f"0 @B@ INDI\n1 NAME Rosa\n{lines}", source("S1", "Baptisms")), [])
        self.assertEqual(check("0 HEAD\n1 SUBM @U1@", person("A", "Tomé /Ventoinha/", "M"))["file_warnings"], [])

    def test_a_date_or_a_place_twice_in_one_event(self) -> None:
        self.assertEqual(self.warnings("0 @B@ INDI\n1 BIRT\n2 DATE 1750\n2 PLAC Vila Nova\n2 DATE 1751"), [
            "DATE or PLAC twice in one event: @B@ BIRT DATE. Programs read only one of them. Keep the right line, and put the other into a note."])
        self.assertIn("@F@ MARR PLAC.", self.warnings("0 @F@ FAM\n1 HUSB @A@\n1 MARR\n2 PLAC Vila Nova\n2 PLAC Vila Velha")[0])
        for lines in ("1 BIRT\n2 DATE 1750\n1 BIRT\n2 DATE 1751", "1 BIRT\n2 DATE 1750\n2 SOUR @S1@\n3 DATA\n4 DATE 1755\n4 DATE 1756", "1 BIRT\n2 DATE 1750\n2 _DISPUTED_DATE 1751", "1 _LOG\n2 DATE 1750\n2 DATE 1751"):
            with self.subTest(lines):
                self.assertEqual(self.warnings(f"0 @B@ INDI\n{lines}", source("S1", "Baptisms")), [])

    def test_a_jump_in_the_level_numbers(self) -> None:
        for lines, place in (("1 BIRT\n3 PLAC Vila Nova", "@B@ BIRT PLAC"), ("1 NOTE Old\n2 CONT text\n3 PAGE 5", "@B@ NOTE PAGE"), ("1 NOTE Old\n3 CONT text", "@B@ NOTE CONT"), ("2 DATE 1750", "@B@ DATE")):
            with self.subTest(place):
                self.assertEqual(self.warnings(f"0 @B@ INDI\n{lines}"), [
                    f"Jump in the level numbers: {place}. A line above it is missing, so programs lose this one. Put the missing line back, or correct the number."])
        for lines in ("1 NOTE Old\n2 CONT text\n3 CONC more\n2 CONT end\n1 SEX F", "1 NOTE Old\n2 CONT text\n2 SOUR @S1@\n3 PAGE 5", "1 BIRT\n2 SOUR @S1@\n3 DATA\n4 TEXT Act\n5 CONT end\n1 DEAT Y"):
            with self.subTest(lines):
                self.assertEqual(self.warnings(f"0 @B@ INDI\n{lines}", source("S1", "Baptisms")), [])

    def test_one_number_for_two_records(self) -> None:
        wanted = "One number for two records: {}. Many programs read only the first. Give one a new number, or join the two."
        self.assertEqual(self.warnings(source("S1", "Baptisms"), source("S1", "Burials")), [wanted.format("@S1@")])
        self.assertEqual(self.warnings("0 @A@ FAM\n1 HUSB @A@"), [wanted.format("@A@")])
        tree = gm.parse_tree(gedcom(source("S1", "Baptisms"), source("S1", "Burials"), person("A", "Rosa /Melro/", "F"), person("A", "Tomé /Ventoinha/", "M")))
        self.assertEqual((tree.titles["@S1@"], tree.people["@A@"].name), ("Baptisms", "Rosa Melro"))

    def test_many_places_give_one_line_and_no_private_word(self) -> None:
        records = [f"0 @L{n}@ INDI\n1 NAME Zulmira /Cotovia/\n1 BIRT\n2 DATE 3 MAY 1971\n2 DATE 4 MAY 1971\n1 SOUR @S{n}@" for n in range(12)]
        report = check(*records)
        self.assertEqual(report["file_warnings"][0], "No such record in the file: @L0@ SOUR @S0@, @L1@ SOUR @S1@, @L2@ SOUR @S2@ and 9 more. Add the record, or take the link out.")
        self.assertEqual(len(report["file_warnings"]), 2)
        text = tc.format_report(report, 3)
        self.assertIn("! DATE or PLAC twice in one event: @L0@ BIRT DATE", text)
        for secret in ("Zulmira", "1971"):
            self.assertNotIn(secret, text)


class PrivacyTests(unittest.TestCase):
    def test_possibly_living_people_are_listed_by_id_only(self) -> None:
        report = check(
            person("P", "Graça /Cotovia/", "F", "BIRT 5 MAY 1950"), person("Q", "Hélder /Cotovia/", "M", "+1 FAMC @F@"),
            person("D", "Tomé /Cotovia/", "M", "BIRT 1920", "DEAT 1999"), person("O", "Rosa /Cotovia/", "F", "BIRT 1850"),
            person("N", "Zita /Cotovia/", "F"), family("F", "D", "P", "Q"),
        )
        living = {f["records"][0] for f in report["findings"] if f["test"] == "maybe-living"}
        self.assertEqual(living, {"@P@", "@Q@", "@N@"})
        text = json.dumps(report, ensure_ascii=False)
        for secret in ("Graça", "Hélder", "Zita", "1950"):
            self.assertNotIn(secret, text)

    def test_dates_of_possibly_living_people_stay_out_of_every_finding(self) -> None:
        def couple(n: int) -> tuple[str, ...]:
            man = person(f"H{n}", "Hélder /Cotovia/", "M", "BIRT 1 JUN 1971", "+1 DEAT Y")
            woman = person(f"W{n}", "Graça /Melro/", "F", "BIRT 1 JUN 1971", "+1 DEAT", "+2 _DISPUTED_DATE 3 MAY 1978")
            children = [person(f"C{n}", "Zita /Cotovia/", "F", "BIRT 9 FEB 1981"), person(f"D{n}", "Rui /Cotovia/", "M", "BIRT 9 MAY 1981", "BAPM 9 MAY 1982")]
            return man, woman, *children, family(f"F{n}", f"H{n}", f"W{n}", f"C{n}", f"D{n}", wedding="1 JUN 1971")
        other = person("X", "Tecla /Papoila/", "F", "BIRT 5 MAY 1976")
        report = check(*couple(1), *couple(2), other, family("G", "H1", "X", wedding="7 AUG 1979"))
        wanted = {
            "duplicate-couple", "births-too-close", "marriage-age", "parent-age", "wedding-date-copied", "same-date-relatives",
            "birth-baptism-year", "born-after-parent-death", "other-marriage", "maybe-living",
        }
        self.assertEqual(wanted - found(report), set())
        text = json.dumps(report, ensure_ascii=False)
        for secret in ("1971", "1976", "1978", "1979", "1981", "1982", "Hélder", "Graça", "Zita", "Rui", "Tecla"):
            self.assertNotIn(secret, text)

    def test_no_key_gives_a_hidden_date_away(self) -> None:
        """The key is made from the dates. With a key and a program somebody could try every day of a hundred years."""
        def keys(day: str) -> dict[str, str]:
            single = person("L", "Zita /Cotovia/", "F", f"BIRT {day}", f"BAPM {day}")
            couple = person("H", "Rui /Cotovia/", "M", f"BIRT {day}"), person("W", "Graça /Melro/", "F", "BIRT 1850", "DEAT 1899"), family("F", "H", "W", wedding=day)
            widow = person("D", "Gil /Cotovia/", "M", "BIRT 1980", "DEAT 1999", "+2 PLAC Vila Nova"), person("X", "Ana /Melro/", "F", "BIRT 1979"), family("G", "D", "X", wedding=day)
            report = check(single, *couple, *widow)
            self.assertIn("marriage-age", found(report))
            self.assertLessEqual({"birth-is-baptism", "maybe-living"}, found(report))
            return {f["message"].split(": ")[0] + f["test"]: f["key"] for f in report["findings"] if set(f["records"]) & {"@L@", "@H@", "@F@", "@D@", "@G@"}}

        self.assertEqual(keys("3 MAY 1985"), keys("4 JUN 1986"))
        dead = [check(person("L", "Zita /Cotovia/", "F", f"BIRT {day}", f"BAPM {day}", "DEAT 1790"))["findings"] for day in ("3 MAY 1785", "4 JUN 1786")]
        self.assertNotEqual(*({f["key"] for f in findings if f["test"] == "birth-is-baptism"} for findings in dead), "for the dead a changed date asks for a new look")

    def test_an_unreadable_wedding_date_of_a_living_couple_is_hidden(self) -> None:
        words = "on the 4th of May 1985, in the evening"
        for husband, hidden in ((("BIRT 1960",), True), (("BIRT 1700", "DEAT 1770"), False)):
            report = check(person("H", "Rui /Cotovia/", "M", *husband), person("W", "Graça /Melro/", "F", "BIRT 1710", "DEAT 1790"), family("F", "H", "W", wedding=words))
            with self.subTest(husband):
                self.assertEqual(report["dates_not_understood"], ["@F@: (hidden)" if hidden else f"@F@: {words}"])
        self.assertIn("! 1 date could not be read, and nothing was compared with it: @F@: on the 4th", tc.format_report(report, 5))
        self.assertIn("! 2 dates could not be read, and nothing was compared with them: ", tc.format_report(check(person("A", "Gil /Melro/", "M", "BIRT in the spring", "DEAT on a Monday")), 5))

    def test_many_birthdays_on_one_day_hide_a_living_one(self) -> None:
        days = CopiedBirthdayTests.DAYS
        others = [person(f"A{n}", "Tomé /Ventoinha/", "M", f"BIRT {days[n]}", f"BAPM {days[n + 7 * (n > 8)]}", "DEAT 1790") for n in range(27)]
        report = check(*others, person("L", "Zita /Cotovia/", "F", "BIRT 3 MAY 1985", "BAPM 3 MAY 1985"))
        item = next(f for f in report["findings"] if f["records"] == ["@L@"] and f["test"] == "birth-is-baptism")
        self.assertIn("@L@ (possibly living): birth and baptism have the same date (date hidden), like 9 other people", item["message"])
        for secret in ("Zita", "1985", "3 MAY"):
            self.assertNotIn(secret, json.dumps(report, ensure_ascii=False).replace("3 MAY 173", ""))

    def test_no_distance_beside_a_shown_date_gives_a_hidden_date_away(self) -> None:
        for test, parents, wedding, elder, younger in (
            ("parent-age", "1921", "", "", "1932"), ("parent-age", "1885", "", "", "1950"), ("births-too-far-apart", "1885", "", "1905", "1950"),
            ("born-before-wedding", "1900", "1935", "", "1925"), ("born-long-after-wedding", "1900", "1920", "", "1955"),
        ):
            for death, hidden in (("+1 DEAT Y", True), ("DEAT 1990", False)):
                children = [person("K", "Zita /Papoila/", "F", f"BIRT {younger}", death)] + ([person("E", "Rui /Papoila/", "M", f"BIRT {elder}", "DEAT 1990")] if elder else [])
                couple = person("H", "Tomé /Papoila/", "M", f"BIRT {parents}", "DEAT 1990"), person("W", "Rosa /Melro/", "F", f"BIRT {parents}", "DEAT 1990")
                report = check(*couple, *children, family("F", "H", "W", "K", *(["E"] if elder else []), wedding=wedding))
                messages = [f["message"] for f in report["findings"] if f["test"] == test]
                with self.subTest(test=test, hidden=hidden, messages=messages):
                    self.assertTrue(messages)
                    self.assertEqual(any(re.search(r"\d+ (?:years?|days)\b|at (?:most|least) \d", message) for message in messages), not hidden)

    def alike(self, test: str, first: tuple, second: tuple) -> tuple[str, ...]:
        """Records in which this test finds something equal, or close together, in @A@ and @B@. Both take the death that they are given."""
        def one_of(xref: str, name: str, *facts: str) -> str:
            return person(xref, name, "F", *facts, *(first if xref == "A" else second))

        old, day = ("DEAT 1999",), "BIRT 1 JUN 1971"
        rui, gil = (person(xref, f"{name} /Melro/", "M", "BIRT 1945", *old) for xref, name in (("H", "Rui"), ("J", "Gil")))
        mother = person("M", "Eva /Pisco/", "F", "BIRT 1946", *old)
        husbands = (person("V", "Ivo /Tordo/", "M", "BIRT 1969", *old), person("X", "Ivo /Tordo/", "M", "BIRT 1969", *old))
        return {
            "same-date-relatives": (one_of("A", "Zita /Melro/", day), one_of("B", "Ana /Melro/", day), rui, mother, family("F", "H", "M", "A", "B")),
            "births-too-close": (one_of("A", "Zita /Melro/", day), one_of("B", "Ana /Melro/", "BIRT 1 OCT 1971"), rui, mother, family("F", "H", "M", "A", "B")),
            "same-name-children": (one_of("A", "Zita /Melro/", day), one_of("B", "Zita /Melro/", "BIRT 1 OCT 1975"), rui, mother, husbands[0], family("F", "H", "M", "A", "B"), family("G", "V", "B")),
            "duplicate-person": (one_of("A", "Zita /Melro/", day), one_of("B", "Zita /Melro/", day)),
            "one-person-other-parents": (one_of("A", "Zita /Melro/", day), one_of("B", "Zita /Melro/", day), rui, gil, family("F", "H", "", "A"), family("G", "J", "", "B")),
            "duplicate-couple": (one_of("A", "Zita /Melro/"), one_of("B", "Zita /Melro/"), *husbands, family("F", "V", "A", wedding="7 AUG 1995"), family("G", "X", "B", wedding="7 AUG 1995")),
            "copies-differ": (one_of("A", "Zita /Melro/", day), one_of("B", "Zita /Melro/", "BIRT 1 JUN 1972"), *husbands, family("F", "V", "A"), family("G", "X", "B")),
            "one-wedding-two-partners": (one_of("A", "Zita /Melro/"), one_of("B", "Luísa /Cotovia/"), *husbands, family("F", "V", "A", wedding="7 AUG 1995"), family("G", "X", "B", wedding="7 AUG 1995")),
            "wedding-date-copied": (one_of("A", "Zita /Melro/"), one_of("B", "Luísa /Melro/", "BIRT 7 AUG 1971"), rui, family("F", "H", "A", "B", wedding="7 AUG 1971")),
        }[test]

    def test_two_lines_together_give_no_living_person_away(self) -> None:
        """ "Both have the same birthday (date hidden)" stood in one line, and the birthday of the dead twin in the next."""
        dead = ("DEAT 1999",)
        for test in ("same-date-relatives", "births-too-close", "same-name-children", "duplicate-person", "one-person-other-parents", "duplicate-couple", "copies-differ", "one-wedding-two-partners", "wedding-date-copied"):
            with self.subTest(test):
                self.assertIn(test, found(check(*self.alike(test, dead, dead))))
                for both in ((), dead), (dead, ()):
                    report, lines = check(*self.alike(test, *both)), check(*self.alike(test, *both), only=[tr.COMPARE])["findings"]
                    self.assertGreaterEqual(report["pairs_to_compare"], 1)
                    self.assertNotIn("Compare @", json.dumps(report["findings"]))
                    self.assertIn(("@A@", "@B@"), [tuple(r for r in f["records"] if r in ("@A@", "@B@")) for f in lines])
                    for secret in ("Zita", "Luísa", "Ana", "1971", "1972", "1975", "1995", "day", "name", "birth", "wedding", "twice", "apart", "@F@", "@G@"):
                        self.assertNotIn(secret, json.dumps(lines, ensure_ascii=False))
                    self.assertNotIn(test, found(report))
                    self.assertEqual(found(check(*self.alike(test, *both), only=[test])), set())
                living = [f for only in ([test], [tr.COMPARE]) for f in check(*self.alike(test, (), ()), only=only)["findings"]]
                self.assertTrue(living)
                for secret in ("Zita", "Luísa", "1971", "1972", "1975", "1995"):
                    self.assertNotIn(secret, json.dumps(living, ensure_ascii=False))

    def test_advice_that_quotes_a_comparison_gives_nobody_away(self) -> None:
        """The closer limit for the mother rests on a child, and its brother or sister was born four months later."""
        for death, words in ((("DEAT 1998",), "Then births-too-close says: @A@ Zita Melro (born 3 MAY 1950) and @B@ Ana Melro (born 3 SEP 1950) are 123 days apart"), ((), f"Then {tr.COMPARE} finds a pair of records. So one of these records")):
            report = check(
                person("M", "Eva /Pisco/", "F", "BIRT BEF 1960", "DEAT 1990"), person("A", "Zita /Melro/", "F", "BIRT 3 MAY 1950", "DEAT 1999"),
                person("B", "Ana /Melro/", "F", "BIRT 3 SEP 1950", *death), family("F", "", "M", "A", "B"), only=["loose-limit"])
            with self.subTest(words):
                self.assertIn(words, one(report, "loose-limit")["message"])
                self.assertEqual("SEP" in json.dumps(report), bool(death))

    def test_a_report_with_few_tests_always_says_what_it_leaves_out(self) -> None:
        """Only when something was left out would tell that there is something."""
        sentence = f"A comparison with somebody who may be living has its own name and is not in this report: --only {tr.COMPARE}"
        for death in ((), ("DEAT 1999",)):
            records = self.alike("duplicate-person", ("DEAT 1999",), death)
            self.assertIn(sentence, tc.format_report(check(*records, only=["duplicate-person"]), 20))
            for more in ({}, {"only": ["duplicate-person", tr.COMPARE]}):
                text = tc.format_report(check(*records, **more), 20)
                self.assertNotIn(sentence, text)
                self.assertEqual("1 pair of records, one of them about somebody who may be living, has something equal or too close together." in text, not death)
                self.assertNotIn("Compare @", text)
        self.assertEqual(found(check(*self.alike("duplicate-person", ("DEAT 1999",), ()), only=[tr.COMPARE])), {tr.COMPARE})

    def test_the_age_at_a_hidden_wedding_gives_nothing_away(self) -> None:
        """Born in 1980 and "at most 5 at the wedding": then the wedding was in 1985."""
        for death, words in (((), "was too young at the wedding (date hidden)."), (("DEAT 2001", "+2 PLAC Vila Nova"), "was at most 5 at the wedding (3 MAY 1985).")):
            couple = person("D", "Gil /Cotovia/", "M", "BIRT 1980", "DEAT 1999", "+2 PLAC Vila Nova"), person("X", "Ana /Melro/", "F", "BIRT 1960", *death)
            self.assertIn(words, one(check(*couple, family("G", "D", "X", wedding="3 MAY 1985")), "marriage-age")["message"])

    def test_the_tests_of_names_and_cited_acts_hide_living_people_too(self) -> None:
        birth = ("BIRT 1 JUN 1971", "+2 SOUR @S1@")
        report = check(
            *many("Zulmira /Melro/", "F"), source("S1", "Baptism of Zulmira, 1 June 1971"), source("S2", "Baptism of Hélder, 9 May 1973"),
            person("A", "Zulmira /Cotovia/", "M", *birth, "+1 OCCU See page 7.pdf", "+1 NOTE Told by @B@ Tecla Papoila."),
            person("B", "Hélder /Cotovia/ (tio)", "M", "BIRT 1 MAY 1973", "+1 BAPM", "+2 DATE 9 MAY 1974", "+2 SOUR @S2@"),
            person("P", "Hélder /Ventoinha/", "M", "BIRT 1950"), person("Q", "Graça /Papoila/", "F", "BIRT 1951"), person("V", "Tecla /Melro/", "F", "BIRT 1973"),
            family("F", "P", "Q", "B", wedding="4 JUL 1972"), family("G", "B", "V", wedding="8 JUL 1984"),
        )
        wanted = {"name-and-sex", "birth-from-baptism", "title-date", "number-and-name", "relative-word-in-name", "junk-in-field"}
        self.assertEqual(wanted - found(report), set())
        text = json.dumps([f for f in report["findings"] if f["test"] != "unconnected"], ensure_ascii=False)  # the dead namesakes stand there
        for secret in ("Hélder", "Graça", "Zulmira", "Tecla", "1971", "1972", "1973", "1974", "1984", "page 7"):
            self.assertNotIn(secret, text)
        young = check(
            person("P", "Hélder /Ventoinha/", "M"), person("Q", "Graça /Papoila/", "F"), person("B", "Rui /Ventoinha/", "M"), person("V", "Tecla /Melro/", "F", "BIRT 1973"),
            family("F", "P", "Q", "B", wedding="4 JUL 1972"), family("G", "B", "V", wedding="8 JUL 1984"),
        )
        self.assertIn("@B@ (possibly living) married too early, compared with the wedding of the parents @P@ (possibly living) and @Q@ (possibly living) (date hidden).", one(young, "generation-gap")["message"])

    def test_a_contradiction_about_somebody_who_may_be_living_is_a_question(self) -> None:
        """Her dates are hidden, so no other test compares them. Only the list of people who may be living can say that one of them is wrong."""
        def level(*mother: str, child: str = "BIRT 1975") -> str:
            report = check(person("M", "Rosa /Papoila/", "F", *mother), person("C", "Gil /Melro/", "M", child), family("F", "", "M", "C"))
            return next(f for f in report["findings"] if f["test"] == "maybe-living" and f["records"] == ["@M@"])["level"]

        self.assertEqual(level("BIRT 1850"), "review")
        self.assertEqual(level("DEAT 1900"), "review")
        self.assertEqual(level("BIRT 1850", "CENS 1990"), "review")
        self.assertEqual(level("BIRT 1950"), "advice")
        self.assertEqual(level(), "advice")

    def test_a_death_needs_more_than_a_tick(self) -> None:
        """`DEAT` and `DEAT Y` alone do not show the death of somebody born less than 110 years ago."""
        def listed(*lines: str) -> bool:
            return "maybe-living" in found(check(person("P", "Graça /Cotovia/", "F", *lines)))

        self.assertTrue(listed("BIRT 1950", "+1 DEAT"))
        self.assertTrue(listed("BIRT 1950", "+1 DEAT Y"))
        self.assertTrue(listed("BAPM 3 MAY 1990"))
        for proof in ("+2 DATE 1999", "+2 PLAC Vila Nova", "+2 SOUR @S1@", "+2 NOTE Obituary in the paper"):
            self.assertFalse(listed("BIRT 1950", "+1 DEAT Y", proof), proof)
        self.assertTrue(listed("BIRT 1950", "+1 DEAT Y", "+2 _DISPUTED_DATE 1978"))
        self.assertFalse(listed("BIRT 1850", "+1 DEAT Y"))
        self.assertFalse(listed("+1 DEAT Y"))

    def test_old_relatives_show_that_an_undated_person_is_dead(self) -> None:
        report = household(person("A", "Tomé /Ventoinha/", "M"), person("B", "Rosa /Ventoinha/", "F", "+1 FAMS @G@"), "0 @G@ FAM\n1 WIFE @B@")
        self.assertNotIn("maybe-living", found(report))

    def test_one_wrong_link_does_not_make_a_young_person_dead(self) -> None:
        """A father who died in 1740 stood at somebody born in 1990. The rule "old relatives show that somebody is dead" hid that person."""
        father, mother = person("A", "Tomé /Ventoinha/", "M", "BIRT 1700", "DEAT 1740"), person("B", "Rosa /Papoila/", "F")
        young, sibling = person("P", "Graça /Ventoinha/", "F", "BIRT 4 MAY 1990"), person("Q", "Rui /Ventoinha/", "M")
        old, wed = person("O", "Ivo /Ventoinha/", "M", "BIRT 1735"), person("W", "Zita /Ventoinha/", "F")
        homes = family("F", "A", "B", "P", "Q", "O", "W"), family("G", "", "W", wedding="11 NOV 1744")
        report = check(father, mother, young, sibling, old, wed, *homes)
        living = {f["records"][0]: f["message"] for f in report["findings"] if f["test"] == "maybe-living"}
        self.assertEqual(living.keys(), {"@P@", "@Q@", "@B@"})  # not @W@: her own wedding shows how old she is
        self.assertIn("by the own date born less than 110 years ago", living["@P@"])
        self.assertIn("the dates in this family contradict each other", living["@Q@"])
        self.assertNotIn("1990", json.dumps(report, ensure_ascii=False))
        dead = check(father, mother, person("P", "Graça /Ventoinha/", "F", "BIRT 4 MAY 1990", "DEAT 7 JUN 1991"), sibling, old, wed, *homes)
        self.assertEqual({f["records"][0] for f in dead["findings"] if f["test"] == "maybe-living"}, {"@Q@", "@B@"})  # the brother may still live

    def test_any_recent_date_counts_more_than_an_old_relative(self) -> None:
        """A wrong link to a mother born in 1700 made a woman "dead" who had married in 1970, and the check before publishing let her name through."""
        def listed(*lines: str) -> dict[str, str]:
            return {f["records"][0]: f["message"] for f in check(*lines)["findings"] if f["test"] == "maybe-living"}

        mother, woman, man = person("W", "Rosa /Papoila/", "F", "BIRT 1700", "DEAT 1760"), person("A", "Lia /Melro/", "F"), person("M", "Ivo /Cotovia/", "M")
        wrong = family("F", "", "W", "A")
        self.assertEqual(listed(mother, woman, man, wrong, family("G", "M", "A", wedding="4 MAY 1970")).keys(), {"@A@", "@M@"})
        for alive in ("RESI 9 AUG 1990", "CENS 1950", "CONF 3 JUN 1960", "DEAT AFT 1990"):
            self.assertIn("by an own date alive less than 110 years ago", listed(mother, person("A", "Lia /Melro/", "F", alive), wrong)["@A@"], alive)
        self.assertEqual(listed(person("A", "Lia /Melro/", "F", "RESI 9 AUG 1990"), person("M", "Ivo /Cotovia/", "M", "BIRT 1700", "DEAT 1760"), family("G", "M", "A")).keys(), {"@A@"})
        # the child of that couple has no date. The link may stand on the family record alone, or on the people too
        for link in ((), ("+1 FAMS @G@",)):
            couple = person("A", "Lia /Melro/", "F", "RESI 9 AUG 1990", *link), person("M", "Ivo /Cotovia/", "M", "BIRT 1700", "DEAT 1760", *link)
            self.assertEqual(listed(*couple, person("C", "Gil /Cotovia/", "M"), family("G", "M", "A", "C")).keys(), {"@A@", "@C@"})
        # a typing error in her own birth
        self.assertIn("a date of the last 110 years that doesn't fit the birth", listed(person("A", "Lia /Melro/", "F", "BIRT 17 SEP 1859", "RESI 9 AUG 1990"))["@A@"])
        # the woman herself has no date, only her child. Her husband and her brother have none at all
        people = (mother, woman, man, person("B", "Rui /Melro/", "M"), person("C", "Zita /Cotovia/", "F", "BIRT 1995"))
        living = listed(*people, family("F", "", "W", "A", "B"), family("G", "M", "A", "C"))
        self.assertEqual(living.keys(), {"@A@", "@M@", "@B@", "@C@"})
        self.assertIn("the dates in this family contradict each other", living["@A@"])
        # an own birth of 1890 says how old the children may be, whatever stands at the grandmother
        self.assertEqual(listed(mother, person("A", "Lia /Melro/", "F", "BIRT 1890"), person("C", "Zita /Cotovia/", "F"), wrong, family("G", "", "A", "C")).keys(), {"@C@"})

    def test_a_wife_or_a_husband_without_dates_can_be_living(self) -> None:
        """Husband and wife are at most 50 years apart. A bride was at least 12 years old."""
        def listed(*facts: str, wedding: str = "") -> set[str]:
            out = set()
            for known, unknown in (("M", "F"), ("F", "M")):
                couple = person("K", "Gil /Melro/", known, *facts), person("X", "Lia /Pisco/", unknown)
                report = check(*couple, family("F", *(("K", "X") if known == "M" else ("X", "K")), wedding=wedding))
                out.add(",".join(sorted(f["records"][0] for f in report["findings"] if f["test"] == "maybe-living")))
            return out

        self.assertEqual(listed("BIRT 1900", "DEAT 1980"), {"@X@"})
        self.assertEqual(listed("BIRT 1850", "DEAT 1930"), {""})
        self.assertEqual(listed(wedding="1940"), {"@K@,@X@"})
        self.assertEqual(listed(wedding="1920"), {""})

    def test_dead_without_a_date_and_alive_lately(self) -> None:
        for facts, word in ((("BIRT 1950", "+1 DEAT Y"), "born"), (("DEAT AFT 1990",), "alive")):
            self.assertIn(f"and {word} less than 110 years ago", one(check(person("P", "Graça /Cotovia/", "F", *facts)), "maybe-living")["message"])

    def test_a_contradiction_among_old_dates_makes_nobody_young(self) -> None:
        wrong = (person("W", "Rosa /Papoila/", "F", "BIRT 1700"), person("A", "Lia /Melro/", "F"), person("B", "Rui /Melro/", "M"), person("C", "Zita /Cotovia/", "F", "BIRT 1650"))
        self.assertNotIn("maybe-living", found(check(*wrong, family("F", "", "W", "A", "B"), family("G", "", "A", "C"))))
        # married in 1905 by the tree: whether that is right or not, nobody of them lives
        self.assertNotIn("maybe-living", found(check(person("H", "Gil /Melro/", "M", "BIRT 1700"), person("W", "Rosa /Papoila/", "F"), family("F", "H", "W", wedding="4 MAY 1905"))))

    def test_a_grandmother_without_dates_is_not_young_because_of_her_child(self) -> None:
        report = check(person("A", "Tomé /Ventoinha/", "M", "BIRT 1880", "DEAT 1950"), person("B", "Rosa /Papoila/", "F"),
                       person("C", "Graça /Ventoinha/", "F", "BIRT 1921"), family("F", "A", "B", "C"))
        self.assertEqual({f["records"][0] for f in report["findings"] if f["test"] == "maybe-living"}, {"@C@"})

    def test_a_person_without_links(self) -> None:
        report = check(*COUPLE, person("Z", "Zita /Cotovia/", "F", "DEAT 1770"), family("F", "H", "W"))
        self.assertEqual(one(report, "unconnected")["records"], ["@Z@"])


class RunnerTests(unittest.TestCase):
    TREE = gedcom(
        *COUPLE, person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 19 MAY 1790"),
        person("B", "Rosa /Ventoinha/", "F", "BIRT 1 JUN 1726", "DEAT 19 MAY 1790"), family("F", "H", "W", "A", "B"),
        person("K", "Zita /Cotovia/", "F", "BIRT 1 JUN 1730", "DEAT 1 JAN 1720"),
    )

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "invented tree.ged"
        self.path.write_bytes(self.TREE)

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tc.main([str(self.path), *args])
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes_and_text(self) -> None:
        code, text, _ = self.run_cli()
        self.assertEqual(code, 1)
        for part in ("ERROR same-date-relatives (1)", "Why:", "Settle:", "@A@ Tomé Ventoinha", "ERROR event-order (1)"):
            self.assertIn(part, text)
        self.assertEqual(self.run_cli("--only", "odd-name")[0], 0)
        self.assertEqual(self.run_cli("--only", "no-such-test")[0], 2)
        self.path.write_bytes(b"not a tree")
        self.assertEqual(self.run_cli()[0], 2)

    def test_the_report_says_what_a_finding_means_and_what_it_cannot_see(self) -> None:
        text = self.run_cli()[1]
        for part in ("not which side is wrong", "No finding is no proof that a tree is right", "archivist before publish"):
            self.assertIn(part, text)
        self.assertRegex(text, r"Weight: In one real tree \d+ of \d+ of these were later corrected\.")
        clean = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1790"))
        self.assertIn("No finding is no proof", tc.format_report(clean, 10))
        self.assertIn("1 pair of records, one of them about somebody who may be living, has something", tc.pairs_to_compare(1))
        self.assertIn("See it alone", tc.pairs_to_compare(1))
        self.assertIn("2 pairs of records, one of them about somebody who may be living, have something", tc.pairs_to_compare(2))
        report = json.loads(self.run_cli("--json")[1])
        self.assertIn("not which side is wrong", report["meaning"])
        self.assertIn("no proof", report["limits"])
        self.assertIn("weight", report["tests"]["event-order"])
        self.assertFalse(tr.MEASURED.keys() & tr.JUDGED.keys())
        for name, levels in (tr.MEASURED | tr.JUDGED).items():
            self.assertIn(name, tr.TESTS)
            self.assertTrue(all(level in tr.LEVELS and 0 < wrong <= seen for level, seen, wrong in levels), name)
        self.assertEqual(tr.weight("title-date", "review"), "In one real tree 7 of 11 of these were wrong, judged by the cards alone.")
        self.assertEqual(tr.weight("title-date", "advice"), "")

    def test_each_test_alone_finds_what_the_full_run_finds(self) -> None:
        full = json.loads(self.run_cli("--json")[1])["findings"]
        for name in tr.TESTS:
            with self.subTest(name=name):
                alone = json.loads(self.run_cli("--json", "--only", name)[1])["findings"]
                self.assertEqual(alone, [f for f in full if f["test"] == name])

    def test_root_limits_the_report_to_the_ancestors(self) -> None:
        code, text, _ = self.run_cli("--json", "--root", "@A@")
        report = json.loads(text)
        self.assertEqual((code, {f["test"] for f in report["findings"] if f["level"] == "error"}), (1, {"same-date-relatives"}))
        self.assertEqual(report["findings"][0]["generation"], 1)
        self.assertEqual(self.run_cli("--root", "I404")[0], 2)

    def test_root_can_be_a_name_that_only_one_person_has(self) -> None:
        people = (("A", "Rosa /Papoila/", "1 BIRT\n2 DATE 1722\n1 DEAT Y\n"), ("B", "Rosa /Papoila/", "1 BIRT\n2 DATE 1988\n"), ("C", "Tomé /Papoila/", ""), ("D", "Feliciana", ""))
        tree = gm.parse_tree(("0 HEAD\n1 CHAR UTF-8\n" + "".join(f"0 @{ref}@ INDI\n1 NAME {name}\n{rest}" for ref, name, rest in people) + "0 TRLR\n").encode())
        for said in ("@C@", "C", "Tomé Papoila", "tome papoila"):
            self.assertEqual(tc.person_id(tree, said), "@C@")
        self.assertEqual(tc.person_id(tree, "Feliciana"), "@D@")
        with self.assertRaisesRegex(ValueError, r"2 people in this file have this name\. Give the record number of the right one: @A@ \(1722\), @B@\."):
            tc.person_id(tree, "Rosa Papoila")
        for said in ("Rosa", "Ivo Melro", "PERSON", ""):
            with self.assertRaisesRegex(ValueError, "is not a person in this file. Give the record number, such as @I1@, or the full name"):
                tc.person_id(tree, said)

    def test_reviewed_exceptions_need_a_reason_and_end_when_the_dates_change(self) -> None:
        keys = [f["key"] for f in json.loads(self.run_cli("--json")[1])["findings"] if f["level"] == "error"]
        exceptions = self.path.with_name("reviewed.json")
        exceptions.write_text(json.dumps({"ignore": [{"key": k, "reason": ""} for k in keys]}), encoding="utf-8")
        code, _, message = self.run_cli("--ignore", str(exceptions))
        self.assertEqual(code, 2)
        self.assertIn("needs a key and a reason", message)
        exceptions.write_text(json.dumps({"ignore": [{"key": k, "reason": "Both burials read on 3 May 2026, f. 12"} for k in keys]}), encoding="utf-8")
        code, text, _ = self.run_cli("--ignore", str(exceptions))
        self.assertEqual(code, 0)
        self.assertIn("Not shown because a person reviewed them: 2.", text)
        self.path.write_bytes(self.TREE.replace(b"19 MAY 1790", b"20 MAY 1790"))
        code, text, _ = self.run_cli("--ignore", str(exceptions))
        self.assertEqual(code, 1)
        self.assertIn("match nothing now (record changed or fixed): 1.", text)

    def test_text_cut_inside_a_letter_is_joined(self) -> None:
        name = "Tomé /Ventoinha/".encode("utf-8")
        cut = name.index(b"\xa9")
        raw = b"0 HEAD\n1 CHAR UTF-8\n0 @A@ INDI\n1 NAME " + name[:cut] + b"\n2 CONC " + name[cut:] + b"\n0 TRLR\n"
        tree = gm.parse_tree(raw)
        self.assertEqual(tree.people["@A@"].name, "Tomé Ventoinha")
        self.assertTrue(tree.warnings)

    def test_fifteen_thousand_people_take_a_few_seconds(self) -> None:
        pick = random.Random(7)
        firsts = {"M": ("Tomé", "Anselmo", "Baltasar", "Gil", "Rui"), "F": ("Rosa", "Tecla", "Úrsula", "Zita", "Quitéria")}
        lasts = ("Ventoinha", "Papoila", "Cotovia", "Melro", "Serrote", "Pinhão", "Lagarto", "Moinho")
        records = []
        for n in range(3000):
            year = 1600 + n % 250
            ids = [f"I{n * 5 + k}" for k in range(5)]
            for k, xref in enumerate(ids):
                sex = "MFMFM"[k]
                born = year if k < 2 else year + 22 + 3 * k
                name = f"{pick.choice(firsts[sex])} {pick.choice(lasts)} /{pick.choice(lasts)}/"
                records.append(person(xref, name, sex, f"BIRT {pick.randint(1, 28)} MAY {born}", f"DEAT {pick.randint(1, 28)} JUL {born + 60}", "+1 NOTE filho de Gil Melro e de Zita Melro"))
            records.append(family(f"F{n}", *ids[:2], *ids[2:], wedding=f"9 JAN {year + 21}"))
        raw = gedcom(*records)
        started = time.perf_counter()
        report = tc.check_tree(raw, today=TODAY)
        elapsed = time.perf_counter() - started
        self.assertEqual(report["people"], 15000)
        self.assertLess(elapsed, 30, "tree-check became slow")


if __name__ == "__main__":
    unittest.main()
