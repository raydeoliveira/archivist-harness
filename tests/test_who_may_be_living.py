"""One wrong date or one wrong link must not make a living person count as dead.

Hand-made examples showed too few of the ways in which that happens. So these tests also make up true families, in which the life of everybody is
known, leave out many dates as real trees do, make ONE mistake, and ask whether somebody who lives counts as dead.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import gedcom_model as gm  # noqa: E402
import tree_rules as tr  # noqa: E402
from test_tree_check import family, gedcom, person  # noqa: E402

TODAY = date(2026, 1, 1)
RECENT = 1917  # the first full year of the last 110
TREES = 400  # for each kind of mistake
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def living(*records: str) -> dict[str, str]:
    return tr.Facts(gm.parse_tree(gedcom(*records)), gm.day_of(TODAY)).living


def years(number: float) -> timedelta:
    return timedelta(days=int(number * 365.2425))


@dataclass(eq=False)
class Somebody:
    """A true life, and what the tree says about it: (tag, day, how exactly it is written)."""
    id: str
    sex: str
    born: date
    died: date | None
    facts: list[tuple[str, date | None, str]] = field(default_factory=list)
    home: "Couple | None" = None
    couples: list["Couple"] = field(default_factory=list)
    invented: bool = False  # belongs to the mistake

    def near(self) -> set["Somebody"]:
        homes = self.couples + [self.home] * (self.home is not None)
        return {one for home in homes for one in (home.man, home.woman, *home.children)} - {self}


@dataclass(eq=False)
class Couple:
    id: str
    man: Somebody
    woman: Somebody
    children: list[Somebody] = field(default_factory=list)
    facts: list[tuple[str, date | None, str]] = field(default_factory=list)


class TrueFamilies:
    """Some generations between 1700 and today. People die at every age, many dates are missing, and some are only a year or a limit."""

    def __init__(self, seed: str) -> None:
        self.dice, self.people, self.couples = random.Random(seed), [], []
        start = self.dice.choice((self.dice.randint(1700, 1800), self.dice.randint(1800, 1880), self.dice.randint(1860, 1925)))
        man = self.somebody("M", date(start, 1, 1) + years(self.dice.random()))
        woman = self.somebody("F", man.born + years(self.dice.uniform(-5, 11)))
        row, most = [self.couple(man, woman, max(man.born, woman.born) + years(self.dice.uniform(18, 30)))], self.dice.randint(8, 45)
        while row:
            for child in row.pop(0).children:
                day = child.born + years(self.dice.triangular(17, 38, 24))
                if len(self.people) < most and self.dice.random() < .62 and day <= (child.died or TODAY):
                    born = min(child.born + years(self.dice.uniform(-8, 12) * (1 if child.sex == "M" else -1)), day - years(16))
                    partner = self.somebody("F" if child.sex == "M" else "M", born, day)
                    row.append(self.couple(*((child, partner) if child.sex == "M" else (partner, child)), day))
        self.write(self.dice.choice((self.dice.uniform(.15, .5), self.dice.uniform(.4, .95))))

    def somebody(self, sex: str, born: date, married: date | None = None) -> Somebody:
        chance = self.dice.random()
        age = self.dice.uniform(0, 12) if chance < .14 else self.dice.triangular(20, 100, 76) if chance < .97 else self.dice.uniform(95, 104)
        died = born + years(age)
        if married and died < married:
            died = married + years(self.dice.uniform(.2, 40))
        one = Somebody(f"@I{len(self.people) + 1}@", sex, born, died if died <= TODAY else None)
        self.people.append(one)
        return one

    def couple(self, man: Somebody, woman: Somebody, married: date) -> Couple:
        home = Couple(f"@F{len(self.couples) + 1}@", man, woman)
        for one in (man, woman):
            one.couples.append(home)
            if one.died and one.died < married:
                one.died = married + years(1)
        home.facts.append(("MARR", married, "day"))
        self.couples.append(home)
        day, last = married, min(man.died or TODAY, woman.died or TODAY, woman.born + years(46), man.born + years(72))
        for _ in range(self.dice.randint(0, 7)):
            day += years(self.dice.uniform(1, 4.5))
            if day < last:
                child = self.somebody(self.dice.choice("MF"), day)
                child.home = home
                home.children.append(child)
        return home

    def write(self, chance: float) -> None:
        """What the tree knows. `chance`: how many of the births and weddings have a date."""
        dice = self.dice
        for one in self.people:
            if dice.random() < chance:
                one.facts.append(dice.choice((("BIRT", one.born, dice.choice(("day", "day", "year", "about"))), ("BIRT", one.born, "day"), ("BAPM", one.born + timedelta(days=9), "day"))))
            if one.died and (luck := dice.random()) < .25 + .6 * chance:
                one.facts.append(("DEAT", None, "") if luck < .1 else ("DEAT", one.died, dice.choice(("day", "day", "year"))))
            age = ((one.died or TODAY) - one.born).days / 365.2425
            for tag in ("RESI", "CENS", "OCCU", "FACT", "EVEN", "_MILT"):
                if age > 18 and dice.random() < .07:
                    one.facts.append((tag, one.born + years(dice.uniform(18, age)), dice.choice(("day", "year", "before"))))
        for home in self.couples:
            (_, married, _), = home.facts
            home.facts = [("MARR", married, dice.choice(("day", "day", "day", "year", "before")))] * (dice.random() < chance)
            if dice.random() < .05:
                home.facts.append((dice.choice(("DIV", "RESI")), married + ((min(home.man.died or TODAY, home.woman.died or TODAY) - married) * dice.random()), "day"))

    def stranger(self, sex: str, year: int = 0) -> Somebody:
        """Somebody born long ago, who has nothing to do with these families. Sometimes the death is known, too."""
        one = self.somebody(sex, date(year or self.dice.randint(1600, 1880), self.dice.randint(1, 12), 1))
        one.invented, one.facts = True, [("BIRT", one.born, "day")] + [("DEAT", one.died, "day")] * (self.dice.random() < .5)
        return one

    def mistake(self, kind: str) -> str:
        """Makes one mistake near somebody who lives, and says what it was. Empty: this family has no place for it."""
        dice, alive = self.dice, [one for one in self.people if not one.died]
        if not alive:
            return ""
        one = dice.choice(sorted({near for somebody in alive for near in (somebody, *somebody.near())}, key=lambda one: one.id))
        home = dice.choice(one.couples) if one.couples else None
        births, weddings = ([n for n, fact in enumerate(facts) if fact[0] in ("BIRT", "BAPM", "MARR")] for facts in (one.facts, home.facts if home else []))
        if kind == "wrong parents":
            man, woman = self.stranger("M"), None
            woman = self.stranger("F", man.born.year)
            wrong = Couple(f"@F{len(self.couples) + 1}@", man, woman, [one])
            man.couples, woman.couples = [wrong], [wrong]
            self.couples.append(wrong)
            if one.home:
                one.home.children.remove(one)
            one.home = wrong
            return f"{one.id} got parents of {man.born.year}"
        if kind in ("wrong parent", "wrong partner"):
            home = one.home if kind == "wrong parent" else home
            if not home:
                return ""
            role = dice.choice(("man", "woman")) if kind == "wrong parent" else "woman" if home.man is one else "man"
            old, new = getattr(home, role), self.stranger("M" if role == "man" else "F")
            old.couples.remove(home)
            new.couples.append(home)
            setattr(home, role, new)
            return f"{new.id} of {new.born.year} took the place of {old.id} in {home.id}"
        if kind == "wrong child" and home:
            new = self.stranger(dice.choice("MF"))
            new.home = home
            home.children.append(new)
            return f"{new.id} of {new.born.year} became a child of {home.id}"
        if kind in ("wrong century", "wrong decade") and births or kind == "wrong century of a wedding" and weddings:
            facts, (n, *_) = (one.facts, births) if kind != "wrong century of a wedding" else (home.facts, weddings)
            tag, day, how = facts[n]
            less = 100 if "century" in kind else dice.choice((20, 30, 40, 50, 60, 70, 80, 90))
            facts[n] = (tag, day.replace(year=day.year - less, day=1), how)
            return f"{one.id} {tag} {day.year} became {day.year - less}"
        if kind in ("an event of somebody else", "a death of somebody else") and not one.died:
            year = dice.randint(1700, 1900)
            one.facts.append((dice.choice(("RESI", "CENS", "OCCU", "EVEN")) if "event" in kind else "DEAT", date(year, 5, 4), "day"))
            return f"{one.id} got the {one.facts[-1][0]} of {year}"
        if kind == "a probate of somebody else" and not one.died:
            one.facts.append(("PROB", date(dice.randint(1700, 1900), 5, 4), "day"))
            return f"{one.id} got the probate of {one.facts[-1][1].year}"
        if kind == "husband or wife in an old family":
            old = self.stranger("F" if one.sex == "M" else "M")
            wrong = Couple(f"@F{len(self.couples) + 1}@", *((one, old) if one.sex == "M" else (old, one)))
            if dice.random() < .7:
                wrong.facts = [("MARR", old.born + years(dice.uniform(19, 30)), "day")]
            for n in range(dice.randint(0, 3)):
                wrong.children.append(child := self.stranger(dice.choice("MF"), old.born.year + 31 + 2 * n))
                child.home = wrong
            one.couples.append(wrong)
            old.couples = [wrong]
            self.couples.append(wrong)
            return f"{one.id} stands in the family of {old.id} of {old.born.year}"
        return ""

    def records(self) -> list[str]:
        def lines(facts: list[tuple[str, date | None, str]]) -> list[str]:
            out = []
            for tag, day, how in facts:
                text = day and {"day": f"{day.day} {MONTHS[day.month - 1]} {day.year}", "year": f"{day.year}", "about": f"ABT {day.year}", "before": f"BEF {day.year + 2}"}[how]
                out.append(f"1 {tag}\n2 DATE {text}\n" if text else f"1 {tag} Y\n")
            return out
        people = [f"0 {one.id} INDI\n1 NAME Gil /Melro/\n1 SEX {one.sex}\n{''.join(lines(one.facts))}" for one in self.people]
        return people + [
            f"0 {home.id} FAM\n1 HUSB {home.man.id}\n1 WIFE {home.woman.id}\n{''.join(f'1 CHIL {child.id}{chr(10)}' for child in home.children)}{''.join(lines(home.facts))}" for home in self.couples]


def has_recent_fact(one: Somebody) -> bool:
    return any(day and day.year >= RECENT for facts in (one.facts, *(home.facts for home in one.couples)) for _, day, _ in facts)


class ExampleTests(unittest.TestCase):
    """Lia may be living. What stands beside her is what real trees have."""

    OLD_MOTHER = person("W", "Rosa /Papoila/", "F", "BIRT 1700", "DEAT 1760"), family("F", "", "W", "A")

    def lia(self, *facts: str, others: tuple = ()) -> dict[str, str]:
        return living(person("A", "Lia /Melro/", "F", *facts), *others)

    def test_the_reason_says_whether_there_is_a_date(self) -> None:
        self.assertEqual(self.lia(), {"@A@": "no death and no date at all, for this person or any relative"})
        for dated in ("RESI AFT 1850", "BIRT AFT 1715"):
            self.assertEqual(self.lia(dated), {"@A@": "no death, and no date shows a birth more than 110 years ago"}, dated)

    def test_every_dated_line_of_late_shows_somebody_alive(self) -> None:
        """An old mother by a wrong link. The first rule knew only some kinds of facts, so a divorce of 1985 did not count."""
        for fact in ("RESI 1990", "CENS 1950", "EVEN 1995", "FACT 1995", "PROP 1995", "ADOP 1995", "_MILT 1995", "_EMPLOY 1995", "RESI TO 1995", "RESI FROM 1890 TO 1995", "DEAT AFT 1990"):
            self.assertIn("@A@", self.lia(fact, others=self.OLD_MOTHER), fact)
        for tag in ("DIV", "ENGA", "MARB", "MARC", "MARL", "MARS", "ANUL", "DIVF", "_SEPR", "EVEN", "RESI", "MARR"):
            for day in ("1985", "4 MAY 1985", "BEF 1985"):
                home = family("G", "M", "A", extra=(f"1 {tag}", f"2 DATE {day}"))
                listed = self.lia(others=(*self.OLD_MOTHER, person("M", "Ivo /Cotovia/", "M"), home))
                self.assertEqual(listed.keys(), {"@A@", "@M@"}, (tag, day))

    def test_what_is_no_sign_of_life(self) -> None:
        """A task, a link, a stone in a cemetery, a date that somebody rejected, and what comes long after a death."""
        for fact in ("_TODO 1995", "_LINK 2004", "_GRAVE 1995", "_PRIOR_BIRT 1950", "_DISPUTED_DATE 1950", "CHAN 2020", "OBJE 2020", "NOTE Seen in 2019."):
            self.assertEqual(self.lia(fact, "BIRT 1850"), {}, fact)
        self.assertEqual(self.lia("BIRT 1850", "DEAT 1899", "EVEN 1990"), {})  # a memorial

    def test_one_old_date_that_nothing_else_supports(self) -> None:
        """Her own birth says 1850, and her child was born in 1975. If the date is wrong, she may be living. With a second old fact it is the child."""
        child, home = person("C", "Gil /Melro/", "M", "BIRT 1975"), family("G", "", "A", "C")
        reason = self.lia("BIRT 1850", others=(child, home))["@A@"]
        self.assertIn("the own date is far too old for the family, so one date or one link is wrong", reason)
        for second in ("DEAT 1899", "CENS 1880", "OCCU 1871"):
            self.assertEqual(self.lia("BIRT 1850", second, others=(child, home)).keys(), {"@C@"}, second)
        parents = person("W", "Rosa /Papoila/", "F", "BIRT 1822"), family("F", "", "W", "A")
        self.assertEqual(self.lia("BIRT 1850", others=(child, home, *parents)).keys(), {"@C@"})  # her mother is as old as that
        old_father = person("M", "Ivo /Cotovia/", "M", "BIRT 1908"), family("F", "M", "", "A")
        self.assertIn("@A@", self.lia("BIRT 1850", others=old_father))  # older than her own father

    def test_the_death_of_somebody_else(self) -> None:
        for facts, others in (
                (("DEAT 1767", "RESI 2024"), ()), (("DEAT 1767", "BIRT 1950"), ()), (("DEAT 1900",), (family("G", "", "A", wedding="1985"),)),
                (("DEAT 1900",), (person("C", "Gil /Melro/", "M", "BIRT 1985"), family("G", "", "A", "C")))):
            self.assertIn("the death doesn't fit later dates", self.lia(*facts, others=others)["@A@"], facts)
        self.assertEqual(self.lia("BIRT 1850", "DEAT 1900", "RESI 1985"), {})  # two old facts that agree

    def test_a_line_that_says_nothing_is_no_death(self) -> None:
        """Some programs write "Living" into the place of a death that never was. A burial can be ticked like a death, and a day of next year is a slip."""
        for lines in (
                ("+1 DEAT", "+2 PLAC Living"), ("+1 DEAT", "+2 DATE Living", "+2 PLAC ?"), ("+1 DEAT", "+2 PLAC unknown"), ("+1 DEAT", "+2 NOTE desconhecido"), ("+1 DEAT", "+2 CAUS -"),
                ("+1 DEAT Y",), ("+1 DEAT Y", "+2 PLAC unknown"), ("+1 DEAT Y", "+2 NOTE -", "+2 DATE Living"),
                ("+1 BURI Y",), ("+1 CREM Y",), ("BURI AFT 2020",), ("PROB AFT 1990",), ("DEAT 3 MAY 2090",), ("BURI 2031",)):
            self.assertIn("@A@", self.lia("BIRT 1950", *lines), lines)
        for lines in (
                ("+1 DEAT", "+2 PLAC Vila Nova"), ("+1 DEAT Y", "+2 SOUR Deaths, book 3, f. 4"), ("+1 DEAT Y", "+2 CAUS fever"), ("+1 DEAT Y", "+2 NOTE Drowned near the mill."),
                ("+1 DEAT Y", "+2 PLAC unknown", "+3 NOTE Her grave stands near the mill."),
                ("+1 BURI", "+2 PLAC New cemetery of Vila Nova"), ("BURI 1999",), ("PROB 1999",), ("CREM BEF 1999",)):
            self.assertEqual(self.lia("BIRT 1950", *lines), {}, lines)

    def test_a_probate_of_somebody_else(self) -> None:
        self.assertIn("the death doesn't fit later dates", self.lia("BIRT 1975", "PROB 1850")["@A@"])
        father = person("M", "Ivo /Melro/", "M", "BIRT 1945"), family("F", "M", "", "A", wedding="1970")
        self.assertEqual(self.lia("PROB 1850", others=father).keys(), {"@A@", "@M@"})

    def test_a_wrong_link_into_an_old_family(self) -> None:
        """She stands as the wife of a man of 1715. His birth, his death, the wedding and the child all come through this one link, so they are one fact and not four."""
        father = person("N", "Nuno /Melro/", "M", "BIRT 1940", "DEAT 2011"), family("F", "N", "", "A", wedding="1965")
        old = person("T", "Tomé /Pisco/", "M", "BIRT 1715", "DEAT 1785"), person("R", "Rosa /Pisco/", "F", "BIRT 1745", "DEAT 1805"), family("G", "T", "A", "R", wedding="1742")
        self.assertEqual(self.lia(others=(*father, *old)).keys(), {"@A@"})
        self.assertEqual(self.lia(others=old), {})
        self.assertEqual(self.lia(others=(*father, *old, person("Z", "Zita /Papoila/", "F", "BIRT 1700"), family("H", "", "Z", "A"))).keys(), set())  # a mother of 1700 is a second fact

    def test_a_wedding_that_is_wrong_for_one_is_wrong_for_both(self) -> None:
        """The wedding of 1994 stands in the tree as 1894. His parents show it. About her the tree says nothing else."""
        parents = person("W", "Rosa /Papoila/", "F", "BIRT 1935"), family("F", "", "W", "M")
        self.assertEqual(self.lia(others=(person("M", "Ivo /Cotovia/", "M"), family("G", "M", "A", wedding="1894"), *parents)).keys(), {"@A@", "@M@", "@W@"})

    def test_brothers_and_sisters_show_it_even_when_the_parents_are_not_named(self) -> None:
        brother = person("B", "Rui /Melro/", "M", "BIRT 1980")
        self.assertEqual(self.lia("+1 DEAT Y", others=(brother, family("F", "", "", "A", "B"))).keys(), {"@A@", "@B@"})
        old = person("B", "Rui /Melro/", "M", "BIRT 1780")
        self.assertEqual(self.lia(others=(old, family("F", "", "", "A", "B"))), {})

    def test_the_reason_gives_no_date(self) -> None:
        for facts in (("BIRT 1987",), ("DEAT 1767", "RESI 2004"), ("BIRT 1859", "RESI 9 AUG 1990"), ("RESI 1990",)):
            (reason,) = self.lia(*facts).values()
            self.assertNotRegex(reason, r"\b1[0-9]{3}\b|\b2[0-9]{3}\b")


class OneMistakeTests(unittest.TestCase):
    KINDS = (
        "wrong parents", "wrong parent", "wrong partner", "wrong child", "wrong century", "wrong decade", "wrong century of a wedding", "an event of somebody else", "a death of somebody else",
        "a probate of somebody else", "husband or wife in an old family")

    def test_one_mistake_makes_nobody_living_dead(self) -> None:
        """Somebody who has a fact of the last 110 years, or whose parents, children, brothers, sisters or partner have one, must stay on the list.

        A wrong date that fits everything else cannot be seen, such as "born in 1907" of somebody who was at home in 1997. These trees have none.
        """
        for kind in self.KINDS:
            tried, missed = 0, []
            for seed in range(TREES):
                tree = TrueFamilies(f"{kind} {seed}")
                if what := tree.mistake(kind):
                    known = {one for one in tree.people if has_recent_fact(one)}
                    tried, listed = tried + 1, living(*tree.records())
                    missed += [
                        f"seed {seed}: {one.id}, born {one.born.year}. {what}" for one in tree.people
                        if not one.died and not one.invented and one.id not in listed and known & {one, *one.near()}]
            with self.subTest(kind):
                self.assertGreater(tried, 20)
                self.assertEqual(missed, [])

    def test_the_list_stays_short_when_nothing_is_wrong(self) -> None:
        """Whoever calls everybody living makes no mistake above. So the dead people on the list are counted, too, and the living are all there."""
        dead = listed_dead = 0
        for seed in range(TREES):
            tree = TrueFamilies(f"true {seed}")
            listed = living(*tree.records())
            self.assertEqual([one.id for one in tree.people if not one.died and one.id not in listed], [], seed)
            dead += sum(one.died is not None for one in tree.people)
            listed_dead += sum(one.died is not None and one.id in listed for one in tree.people)
        self.assertLess(listed_dead / dead, .3)


if __name__ == "__main__":
    unittest.main()
