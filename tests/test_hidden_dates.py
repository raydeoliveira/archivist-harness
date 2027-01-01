"""Nothing in a report may give away a date of somebody who may be living.

A list of examples finds only the leaks that somebody has thought of. So these tests make up small families, move every hidden
date a few years, and compare the reports. Where the words are the same and a number isn't, the number comes from a hidden date.
"""
from datetime import date
from itertools import combinations
from pathlib import Path
import random
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import gedcom_model as gm  # noqa: E402
import tree_check as tc  # noqa: E402
import tree_rules as tr  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402

TODAY = date(2026, 1, 1)
TREES = 300
MOVES = (-12, 1, 5)  # years
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
FIRST = {"M": ("Anselmo", "Tomé", "Gil", "Ivo"), "F": ("Quitéria", "Rosa", "Tecla", "Zita")}
LAST = ("Ventoinha", "Papoila", "Melro", "Cotovia")
LIVED = (0, 1, 20, 45, 70, 95, 112)
Records = dict[str, str]


class MadeUpTree:
    """Three generations with all the faults that real trees have: wrong links, slips, loose limits, two marriages, notes that disagree."""

    def __init__(self, seed: int) -> None:
        self.dice = random.Random(seed)
        self.lives: dict[str, tuple[str, str, list[str]]] = {}
        self.homes: dict[str, tuple[str, str, list[str], str]] = {}
        start = self.dice.choice((1880, 1900, 1920, 1940))
        first = self.couple(start)
        self.children(first, start, self.dice.randint(1, 4))
        if self.maybe(.5):
            again = self.couple(start + self.dice.randint(0, 10), self.homes[first][0] if self.maybe(.6) else "")
            self.children(again, start + 8, self.dice.randint(0, 2))
        for child in [child for home in self.homes.values() for child in home[2]]:
            for later in (28, 33)[:self.dice.choice((0, 1, 1, 2))]:
                husband = self.lives[child][1] == "M"
                self.children(self.couple(start + later, child if husband else "", "" if husband else child), start + later, self.dice.randint(0, 3))
        for name, _, facts in self.lives.values():
            facts += [f"+1 NOTE {self.note(start + self.dice.randint(0, 80))}"] * self.maybe(.2)

    def maybe(self, chance: float) -> bool:
        return self.dice.random() < chance

    def day(self, year: int) -> str:
        return f"{self.dice.randint(1, 28)} {self.dice.choice(MONTHS)} {year}"

    def when(self, year: int) -> str:
        """Often an exact day, and sometimes one of the other ways to write a date."""
        if self.maybe(.65):
            return self.day(year)
        return self.dice.choice((
            f"{year}", f"BEF {year}", f"AFT {year}", f"ABT {year}", f"BET {year - 3} AND {year + 3}", f"BEF {self.day(year)}", f"AFT {self.day(year)}",
            f"{self.dice.choice(MONTHS)} {year}", f"FROM {year} TO {year + 2}"))

    def note(self, year: int) -> str:
        other = self.dice.choice(list(self.lives.values()))[0].replace("/", "")
        return self.dice.choice((
            f"Born {self.day(year)}.", f"Baptized {self.day(year)}.", f"Married {other} on {self.day(year)}.", f"Died {self.day(year)}.", f"Son of {other}.",
            f"Widower of {other}, who died {self.day(year)}.", "Born and baptized the same day.", f"Born on {self.day(year)}, not {self.day(year)}."))

    def somebody(self, year: int, sex: str, surname: str = "") -> str:
        born, facts = year + self.dice.randint(-3, 3), []
        facts += [f"BIRT {self.when(born)}"] * self.maybe(.75)
        if self.maybe(.45):
            same_day = facts and self.maybe(.15)
            facts.append(f"BAPM {facts[0].removeprefix('BIRT ') if same_day else self.when(born + self.dice.choice((0, 0, 0, 1, 20)))}")
        if self.maybe(.5):
            died = born + self.dice.choice(LIVED)
            facts.append(f"DEAT {self.when(died)}" if self.maybe(.8) else "+1 DEAT Y")
            facts += [f"BURI {self.when(died + self.dice.choice((0, 0, 0, 1, -1)))}"] * self.maybe(.3)
        facts += [f"{self.dice.choice(('RESI', 'OCCU', 'CENS', 'EMIG', 'CONF'))} {self.when(born + self.dice.randint(-5, 90))}"] * self.maybe(.12)
        xref = f"I{len(self.lives) + 1}"
        self.lives[xref] = (f"{self.dice.choice(FIRST[sex])} /{surname or self.dice.choice(LAST)}/", sex, facts)
        return xref

    def couple(self, year: int, husband: str = "", wife: str = "") -> str:
        husband, wife = husband or self.somebody(year, "M"), wife or self.somebody(year + self.dice.randint(-4, 8), "F")
        xref = f"F{len(self.homes) + 1}"
        self.homes[xref] = (husband, wife, [], self.when(year + self.dice.choice((12, 20, 24, 30, 45))) if self.maybe(.75) else "")
        return xref

    def children(self, home: str, year: int, number: int) -> None:
        for _ in range(number):
            surname = self.lives[self.homes[home][0]][0].split("/")[1]
            self.homes[home][2].append(self.somebody(year + self.dice.choice((14, 22, 27, 33, 41, 52)), self.dice.choice("MF"), surname))

    def records(self) -> Records:
        people = {f"@{xref}@": person(xref, name, sex, *facts) for xref, (name, sex, facts) in self.lives.items()}
        return people | {f"@{xref}@": family(xref, husband, wife, *children, wedding=wedding) for xref, (husband, wife, children, wedding) in self.homes.items()}


def facts_of(records: Records) -> tr.Facts:
    return tr.Facts(gm.parse_tree(gedcom(*records.values())), gm.day_of(TODAY))


def moved(records: Records, hidden: set[str], years: int) -> Records:
    """The same tree with other years and days in the hidden records."""
    def other(record: str) -> str:
        record = re.sub(r"\b(1[89]|20)\d\d\b", lambda year: str(int(year[0]) + years), record)
        return re.sub(r"\b\d{1,2}(?= [A-Z]{3} \d{4})", lambda day: str(int(day[0]) % 28 + 1), record)
    return {xref: other(record) if xref in hidden else record for xref, record in records.items()}


def by_records(report: dict) -> dict[tuple, dict]:
    return {(finding["test"], *sorted(finding["records"])): finding for finding in report["findings"]}


def without_numbers(text: str) -> str:
    return re.sub(r"\d+", "#", text)


class HiddenDateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        """For each tree one report for every place to which the hidden dates were moved, as long as the same people count as living."""
        cls.trees: list[tuple[int, tr.Facts, list[dict]]] = []
        for seed in range(TREES):
            records = MadeUpTree(seed).records()
            facts = facts_of(records)
            living = set(facts.living)
            hidden = living | {xref for xref, home in facts.tree.families.items() if living & {*home.spouses}}
            trees = [records, *(moved(records, hidden, years) for years in MOVES)]
            cls.trees.append((seed, facts, [tc.check_tree(gedcom(*tree.values()), today=TODAY) for tree in trees if set(facts_of(tree).living) == living]))

    def test_no_report_changes_with_a_hidden_date(self) -> None:
        """Only the level may change, because it says whether a date can be right at all."""
        compared = 0
        for seed, _, reports in self.trees:
            for one, other in combinations(reports, 2):
                here, there = by_records(one), by_records(other)
                for key in here.keys() & there.keys():
                    a, b = here[key], there[key]
                    same = a["level"] == b["level"]
                    with self.subTest(seed=seed, test=key[0]):
                        if a["message"] == b["message"]:
                            self.assertEqual(*({part: value for part, value in finding.items() if same or part not in ("level", "score")} for finding in (a, b)))
                        else:
                            self.assertNotEqual(without_numbers(a["message"]), without_numbers(b["message"]), (a["message"], b["message"]))
                    compared += 1
                self.assertEqual(one["dates_not_understood"], other["dates_not_understood"])
        self.assertGreater(compared, 10 * TREES)

    def test_no_report_names_somebody_who_may_be_living(self) -> None:
        for seed, facts, reports in self.trees:
            names = {pid: one.name for pid, one in facts.tree.people.items()}
            dead = {name for pid, name in names.items() if pid not in facts.living}
            self.assertEqual([name for pid in facts.living if (name := names[pid]) not in dead and name in str(reports)], [], seed)


if __name__ == "__main__":
    unittest.main()
