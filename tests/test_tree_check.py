"""Tests for tree-check. All families are invented."""
from datetime import date
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import random
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gedcom_model as gm  # noqa: E402
import named_relatives as nr  # noqa: E402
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
        self.assertEqual(items, {("@H@", "@W@", "@F@"): "review", ("@H@", "@A@", "@F@"): "error"})

    def test_birth_one_year_before_the_baptism(self) -> None:
        report = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 5 JUN 1730", "BAPM 5 JUN 1731", "DEAT 1790"))
        self.assertEqual(one(report, "birth-baptism-year")["level"], "error")
        self.assertNotIn("event-order", found(report))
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

    def test_a_dead_child_has_no_husband_or_wife(self) -> None:
        def husband(birth: str, death: str) -> dict:
            return check(person("H", "Anselmo /Ventoinha/", "M", f"BIRT {birth}", f"DEAT {death}"), COUPLE[1], family("F", "H", "W"))
        self.assertEqual(one(husband("3 FEB 1700", "9 SEP 1703"), "died-as-child")["level"], "error")
        self.assertEqual(one(husband("ABT 1702", "9 SEP 1703"), "died-as-child")["level"], "review")
        self.assertNotIn("died-as-child", found(husband("3 FEB 1700", "9 SEP 1723")))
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
        self.assertEqual(one(last("1 AUG 1757"), "births-too-far-apart")["level"], "error")
        self.assertEqual(one(last("1 AUG 1754"), "births-too-far-apart")["level"], "review")
        self.assertNotIn("births-too-far-apart", found(last("1 AUG 1750")))
        self.assertEqual(one(last("1 AUG 1757"), "born-long-after-wedding")["level"], "review")
        self.assertNotIn("born-long-after-wedding", found(last("1 AUG 1754")))
        two_wives = check(
            *COUPLE, person("V", "Zita /Cotovia/", "F", "BIRT 1725", "DEAT 1790"), person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1790"),
            person("B", "Rosa /Ventoinha/", "F", "BIRT 1 AUG 1757", "DEAT 1791"), family("F", "H", "W", "A"), family("G", "H", "V", "B"),
        )
        self.assertNotIn("births-too-far-apart", found(two_wives))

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
        self.assertIn("lifespan", found(check(person("A", "Ivo /Melro/", "M", "BIRT 1764", "CENS 1801", "CENS 1890"))))
        self.assertNotIn("lifespan", found(check(person("A", "Ivo /Melro/", "M", "BIRT 1764", "CENS 1801"))))
        self.assertNotIn("lifespan", found(check(person("A", "Ivo /Melro/", "M", "BIRT 1764", "PROB 1890"))))

    def test_adopted_and_step_children_are_not_births(self) -> None:
        for note in ("+1 FAMC @F@\n2 PEDI adopted", "+1 FAMC @F@\n2 PEDI foster"):
            report = household(person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1706", "DEAT 1790", note), wedding="")
            self.assertNotIn("parent-age", found(report))

    def test_a_link_written_on_one_side_only_is_still_tested(self) -> None:
        report = check(COUPLE[1], person("A", "Tomé /Ventoinha/", "M", "BIRT 1709", "DEAT 1790", "+1 FAMC @F@"), family("F", "", "W"))
        self.assertIn("parent-age", found(report))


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

    def test_second_marriage_while_the_first_spouse_lives(self) -> None:
        self.assertEqual(one(self.successive("12 NOV 1742", "1750"), "remarried-too-early")["level"], "review")

    def test_a_wedding_day_that_stands_elsewhere_in_the_family(self) -> None:
        def item(*records: str) -> tuple[str, str]:
            finding = one(check(*COUPLE, *records), "wedding-date-copied")
            return finding["level"], finding["message"]
        child = person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1790")
        bride = person("V", "Zita /Cotovia/", "F", "DEAT 1790")
        level, text = item(child, bride, family("F", "H", "W", "A", wedding="7 MAY 1750"), family("G", "A", "V", wedding="7 MAY 1750"))
        self.assertEqual(level, "error")
        self.assertIn("the wedding of their child @A@ Tomé Ventoinha", text)
        self.assertEqual(item(family("F", "H", "W", wedding="3 FEB 1700"))[0], "error")
        self.assertEqual(item(child, family("F", "H", "W", "A", wedding="1 JUN 1726"))[0], "review")
        self.assertNotIn("wedding-date-copied", found(check(*COUPLE, child, family("F", "H", "W", "A", wedding="JUN 1726"))))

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

    def test_a_placeholder_is_not_a_parent(self) -> None:
        father = person("H", "Pai /Desconhecido/", "M")
        child = person("A", "Tomé /Ventoinha/", "M", "BIRT 1 JUN 1726", "DEAT 1790")
        item = one(check(father, COUPLE[1], child, family("F", "H", "W", "A")), "odd-name")
        self.assertEqual((item["level"], item["records"]), ("review", ["@H@", "@F@"]))
        self.assertIn("Leave an unknown place empty", item["message"])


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

    def test_a_note_record_at_the_end_of_the_file_counts_too(self) -> None:
        def report(link: str, *records: str) -> dict:
            return check(
                *COUPLE, person("X1", "Baltasar /Cotovia/", "M", "DEAT 1799"), person("X2", "Úrsula /Cotovia/", "F", "DEAT 1799"),
                person("A", "Rosa /Ventoinha/", "F", "BIRT 1730", link, "DEAT 1790"), family("F", "H", "W", "A"), *records, only=["note-parents"],
            )
        note = "0 @N1@ NOTE Pai: Baltasar Cotovia<br>Mãe: Úrsula Cotovia"
        self.assertIn("note-parents", found(report("+1 NOTE @N1@", note)))
        self.assertIn("note-parents", found(report("+1 SOUR @S1@", "0 @S1@ SOUR\n1 NOTE @N1@", note)))

    def test_the_subject_is_the_name_before_the_phrase(self) -> None:
        statement = nr.statements("Baptism of Rosa, daughter of Baltasar Cotovia and Úrsula")[0]
        self.assertEqual((statement.subject, statement.names), ("Rosa", (("father", "Baltasar Cotovia"), ("mother", "Úrsula"))))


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
        report = json.loads(self.run_cli("--json")[1])
        self.assertIn("not which side is wrong", report["meaning"])
        self.assertIn("no proof", report["limits"])
        self.assertIn("weight", report["tests"]["event-order"])
        for name, levels in tr.MEASURED.items():
            self.assertIn(name, tr.TESTS)
            self.assertTrue(all(level in tr.LEVELS and 0 < fixed <= seen for level, seen, fixed in levels), name)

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
