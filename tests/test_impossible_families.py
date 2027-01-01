"""No date is wrong by itself, and still they cannot all be right: does the tree check notice it, and does it accuse nobody else?

These tests make up small true families at the very edge of what is possible: mothers of 13 and of 52, fathers of 14 and of 80, people who die on the
last day before they are 105. Most dates are missing or vague, as in real trees. The tree check must believe all of them. Then one or two mistakes go
in: a date in another century, or a child in a wrong family. A second calculation, which shares no code with the tree check, looks for birthdays that
fit everything. Where there are none, a test has to speak.
"""
from datetime import date, timedelta
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import gedcom_model as gm  # noqa: E402
import tree_check as tc  # noqa: E402
import tree_rules as tr  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402

TODAY = date(2026, 1, 1)
TREES = 1500
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
YOUNGEST, OLDEST = {"F": 13, "M": 14}, {"F": 52, "M": 80}  # at the birth of a child
MARRIED = {"F": 12, "M": 14}
LIFE, COUPLE = 105, 80  # years that somebody lives, and years between the births of a couple, at the most
# What may tell that the dates of a family cannot all be right.
SPEAK = {
    "undated-between", "parent-age", "births-too-far-apart", "born-after-parent-death", "event-order", "lifespan", "generation-gap", "marriage-age",
    "died-as-child", "own-ancestor", "kin-couple", "late-baptism", "birth-baptism-year", "maybe-living",
}


def add(day: date, years: int) -> date:
    """The day on which somebody born on that day is so many years old."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return date(day.year + years, 3, 1)


def days(number: int) -> timedelta:
    return timedelta(days=number)


class Written:
    """A date as a tree has it, and the first and the last day that it can mean. None: open on that side."""

    def __init__(self, dice: random.Random, tag: str, day: date) -> None:
        text, year = f"{day.day} {MONTHS[day.month - 1]} {day.year}", day.year
        before, after = day - days(dice.randint(0, 1500)), day + days(dice.randint(0, 1500))
        forms = [(text, day, day)] * 8 + [
            (str(year), date(year, 1, 1), date(year, 12, 31)), (f"BET {before.year} AND {after.year}", date(before.year, 1, 1), date(after.year, 12, 31)),
            (f"BEF {after.year}", None, date(after.year, 12, 31)), (f"AFT {before.year}", date(before.year, 1, 1), None),
            (f"ABT {year + dice.randint(-25, 25)}", None, None),  # a guess proves nothing
        ]
        self.tag, self.day = tag, day
        self.text, self.first, self.last = dice.choice(forms)


class Village:
    def __init__(self, seed: int) -> None:
        self.dice = random.Random(seed)
        self.sex, self.born, self.died, self.facts, self.homes = {}, {}, {}, {}, []
        edge = self.dice.random() < .6
        self.pick = lambda first, last: self.dice.choice((first, last) if edge and self.dice.random() < .7 else (first + days(self.dice.randint(0, (last - first).days)),))
        people = [self.somebody("M", date(self.dice.choice((1540, 1600, 1700)), 1, 1) + days(self.dice.randint(0, 364)))]
        while len(people) < 6 and self.dice.random() < .8:
            one = self.dice.choice(people)
            other = self.somebody("F" if self.sex[one] == "M" else "M", self.pick(add(self.born[one], -35), add(self.born[one], 35)))
            people += [other, *self.couple(*((one, other) if self.sex[one] == "M" else (other, one)))]
        known = self.dice.choice((.25, .45, .7))
        for who in self.sex:
            possible = (
                ("BIRT", self.born[who], 1), ("BAPM", min(self.born[who] + days(self.dice.choice((0, 8, 366))), self.died[who]), .7),
                ("DEAT", self.died[who], 1), ("BURI", self.died[who] + days(self.dice.choice((0, 1, 30))), .5), ("CENS", self.pick(self.born[who], self.died[who]), .3),
            )
            self.facts[who] = [Written(self.dice, tag, day) for tag, day, often in possible if self.dice.random() < known * often]
        for home in self.homes:
            home[3] = Written(self.dice, "MARR", home[3]) if home[3] and self.dice.random() < known else None

    def somebody(self, sex: str, born: date) -> str:
        who = f"P{len(self.sex)}"
        self.sex[who], self.born[who], self.died[who] = sex, born, self.pick(born + days(self.dice.randint(0, 38000)), add(born, LIFE) - days(1))
        return who

    def couple(self, man: str, woman: str) -> list[str]:
        first = max(add(self.born[man], YOUNGEST["M"]), add(self.born[woman], YOUNGEST["F"]))
        last = min(add(self.born[man], OLDEST["M"]), add(self.born[woman], OLDEST["F"]), self.died[man] + days(300), self.died[woman])
        wedding, parted = max(add(self.born[man], MARRIED["M"]), add(self.born[woman], MARRIED["F"])), min(self.died[man], self.died[woman])
        children = [self.somebody(self.dice.choice("MF"), self.pick(first, last)) for _ in range(self.dice.randint(0, 2)) if first <= last]
        if children or wedding <= parted:
            self.homes.append([man, woman, children, self.pick(wedding, parted) if wedding <= parted else None])
        return children

    def spoil(self) -> "Village":
        """One or two mistakes as they really happen: a date in another century or generation, or a child in the family of a namesake."""
        for _ in range(self.dice.choice((1, 1, 2))):
            who, by = self.dice.choice(list(self.sex)), self.dice.choice((-200, -100, -50, -30, 30, 50, 100, 200))
            home = self.dice.choice(self.homes) if self.homes else None
            if home and self.dice.random() < .4:  # a child too many
                if who not in (home[0], home[1], *home[2]):
                    home[2].append(who)
            elif home and home[3] and self.dice.random() < .3:
                home[3] = Written(self.dice, "MARR", add(home[3].day, by))
            elif self.facts[who]:
                number = self.dice.randrange(len(self.facts[who]))
                fact = self.facts[who][number]
                self.facts[who][number] = Written(self.dice, fact.tag, min(add(fact.day, by), date(1999, 1, 1)))
        return self

    def facts_of_the_tree(self) -> tr.Facts:
        records = [person(who, f"N{who} /Melro{who}/", sex, *(f"{fact.tag} {fact.text}" for fact in self.facts[who])) for who, sex in self.sex.items()]
        records += [family(f"F{number}", man, woman, *children, wedding=wedding.text if wedding else "") for number, (man, woman, children, wedding) in enumerate(self.homes)]
        return tr.Facts(gm.parse_tree(gedcom(*records)), gm.day_of(TODAY))

    def told(self) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        for finding in tc.run_tests(self.facts_of_the_tree(), sorted(SPEAK)):
            if finding.level in ("error", "review"):
                found.setdefault(finding.test, []).append(finding.message)
        return found

    def can_be_true(self) -> bool:
        """Birthdays for everybody that keep every limit: push the earliest possible ones on from relative to relative, until nothing moves."""
        first, last, gone = ({who: end for who in self.sex} for end in (date(1, 1, 1), date(9000, 1, 1), date(9000, 1, 1)))
        links = []
        for who, sex in self.sex.items():
            weddings = [home[3] for home in self.homes if who in home[:2] and home[3]]
            dead = any(fact.tag == "DEAT" for fact in self.facts[who])
            for fact in (*self.facts[who], *weddings):
                if fact.tag == "BURI" and dead:
                    continue  # a grave can be moved
                if fact.first:
                    back = {"BIRT": 0, "BAPM": 366}.get(fact.tag)
                    alive = fact.first - days(31) if fact.tag == "BURI" else fact.first
                    first[who] = max(first[who], fact.first - days(back) if back is not None else add(alive, -LIFE))
                if fact.last:
                    last[who] = min(last[who], add(fact.last, -MARRIED[sex]) if fact.tag == "MARR" else fact.last)
                    if fact.tag in ("DEAT", "BURI"):
                        gone[who] = min(gone[who], fact.last)
        for man, woman, children, wedding in self.homes:
            for child in children:
                for parent in (man, woman):
                    sex = self.sex[parent]
                    links += [(parent, child, YOUNGEST[sex]), (child, parent, -OLDEST[sex])]
                    last[child] = min(last[child], gone[parent] + days(300 if sex == "M" else 0))
            if not wedding or not (wedding.first or wedding.last):  # otherwise the wedding itself is compared with each of the two
                for one, other in ((man, woman), (woman, man)):
                    links.append((one, other, -COUPLE))
                    last[one] = min(last[one], add(min(gone[one], gone[other]), -MARRIED[self.sex[one]]))
        for _ in range(len(self.sex) + 1):
            moved = [(other, day) for one, other, years in links if first[one].year > 1000 and (day := add(first[one], years)) > first[other]]
            if any(first[who] > last[who] for who in self.sex):
                return False
            if not moved:
                return True
            for other, day in moved:
                first[other] = max(first[other], day)
        return False  # somebody is the own ancestor


class ImpossibleFamilyTests(unittest.TestCase):
    def test_a_true_family_is_never_accused(self) -> None:
        for seed in range(TREES):
            village = Village(seed)
            self.assertTrue(village.can_be_true(), seed)
            self.assertEqual({test for test in village.told()} & {"undated-between", "own-ancestor"}, set(), seed)

    def test_dates_that_cannot_all_be_right_are_noticed(self) -> None:
        impossible = alone = 0
        for seed in range(TREES):
            village = Village(seed).spoil()
            told, fits = village.told(), village.can_be_true()
            if fits:
                self.assertEqual({test for test in told} & {"undated-between", "own-ancestor"}, set(), seed)
            else:
                self.assertTrue(told, seed)
                impossible += 1
                alone += set(told) == {"undated-between"}
        self.assertGreater(impossible, TREES / 5)
        self.assertGreater(alone, TREES / 50)  # so many would stay hidden without the test for missing dates


if __name__ == "__main__":
    unittest.main()
