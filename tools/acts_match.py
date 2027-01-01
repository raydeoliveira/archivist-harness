#!/usr/bin/env python3
"""Compare lists of acts with a family tree. `archivist acts match` prints the result. It changes nothing.

An act is compared as a whole: both people of a wedding, a child with both parents, a dead person with husband, wife or
parents. What agrees gives points, and a rare name gives more than a frequent one: 1 point for a name of every tenth
person, 2 points for a name of one in a hundred. The tree and the lists tell how frequent a name is. Other surnames, other
parents and unusual years take points away. So does the size of the tree, because in a large one more agrees by chance.
One equal name alone is no hint. Whoever uses a hint opens the page first, because the list may be misread.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import permutations
from math import log10
from pathlib import Path
import re
import sys
from typing import Callable, Iterable

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import acts_index as ai  # noqa: E402
import gedcom_model as gm  # noqa: E402
import tree_rules as tr  # noqa: E402
import vault_lookup as vl  # noqa: E402

KNOWN, PROBABLE, POSSIBLE, NOBODY, HIDDEN = "in_the_tree", "probable", "possible", "nobody", "hidden"
_ORDER = (KNOWN, PROBABLE, POSSIBLE)
ENOUGH, LEAST = 2.0, 1.0  # points that make a hint probable, and points that make it possible
UNSURE = 2.0  # so many more are needed when the reader was not sure of a name
EQUAL = 0.5  # two couples fit equally well when no more points than this lie between them
SAME_DAY, OTHER_DAY = 4.0, -2.0  # the tree has this very day for the event, or a wedding or a death in quite another year
DOUBLE_WEDDING = 2.0  # another child of the couple married on this very day
OTHER_NAME, SELDOM = -1.0, -1.7  # another surname; a surname that only a parent has, although the person has one too
MISREAD = -1.5  # another first name, although all the rest agrees
SMALL_TREE = 1000  # couples. A smaller tree is only a part of its village
SAMPLE = 100  # names. In a source with fewer names a share is mostly a guess
NEAR = 400  # days: two dates this close may be one date that somebody misread
FEW = 3  # more people than this with one name say nothing
ANOTHER = "Is it another couple with these names?"
LATE_BAPTISM, SOON_BURIED = tr.LATE_BAPTISM_DAYS, 5  # days after the birth, days after the death
_PLACE_LINE = re.compile(r"\s*\d+\s+PLAC\s+(.+)")
_HUSBAND = {"person": "father", "partner": "mother"}  # the part that a person of a wedding has in the new family
_DAYS = {"baptism": ("BIRT", "BAPM", "CHR"), "wedding": ("MARR",), "burial": ("DEAT", "BURI", "CREM"), "confirmation": ("CONF",)}
_KIND = {tag: kind for kind, tags in _DAYS.items() for tag in tags}
_DAY_NAMES = {"BIRT": "birth", "DEAT": "death"} | {tag: kind for tag, kind in _KIND.items() if tag not in ("BIRT", "DEAT")}


def _years(number: float) -> int:
    return int(number * gm.YEAR)


def _place_words(text: str) -> set[str]:
    return {word for word in gm.fold_words(text) if len(word) > 2} - gm.PARTICLES


def _close(a: gm.DateValue, b: gm.DateValue) -> bool:
    """One figure misread: within a month, or the same day and month in another year."""
    return abs(a.low - b.low) <= 31 or bool(a.ymd and b.ymd and a.ymd[1:] == b.ymd[1:])


def _near(a: gm.DateValue, b: gm.DateValue) -> bool:
    """Close enough for a misread date."""
    return abs(a.low - b.low) <= NEAR or _close(a, b)


def _soon_after(told: gm.DateValue | None, day: gm.DateValue, days: int) -> bool:
    return bool(told and told.exact and day.exact and 0 <= day.low - told.low <= days)


def _is_name(key: gm.NameKey) -> bool:
    """A first name that can be compared, not "Unknown" or a single letter."""
    return len(key.first) > 1 and key.first not in gm.UNKNOWN_WORDS and not key.nobody


# --------------------------------------------------------------------------------------
# Names in any spelling, and how rare they are
# --------------------------------------------------------------------------------------

def _of_a_woman(name: str) -> bool:
    return name.rstrip("s").endswith("a")


def same_first(a: str, b: str) -> bool:
    """One first name in two spellings. Francisco and Francisca are two people, and so are Domingos and Domingas."""
    return a == b or _of_a_woman(a) == _of_a_woman(b) and gm.alike(a, b)


def _same_surname(a: str, b: str) -> bool:
    return ai.surnames_meet((a,), (b,))


def _letters(word: str) -> int:
    """The letters of a word as bits. Two spellings of one name differ in few letters, and that is quick to test."""
    bits = 0
    for letter in word:
        bits |= 1 << ord(letter) % 64
    return bits


class _Words:
    """The words in the names of a tree, with the people who have them."""

    def __init__(self, same: Callable[[str, str], bool]) -> None:
        self.people: dict[str, set[str]] = defaultdict(set)
        self._same = same
        self._letters: dict[str, int] = {}
        self._found: dict[str, set[str]] = {}
        self._who: dict[str, set[str]] = {}

    def add(self, word: str, pid: str) -> None:
        self.people[word].add(pid)
        self._letters[word] = _letters(word)

    def like(self, word: str) -> set[str]:
        """This word as the tree writes it, in every spelling that it has there."""
        if word not in self._found:
            bits = _letters(word)
            self._found[word] = {other for other, have in self._letters.items() if (have ^ bits).bit_count() <= 4 and self._same(word, other)}
        return self._found[word]

    def who(self, word: str) -> set[str]:
        if word not in self._who:
            self._who[word] = set().union(*(self.people[other] for other in self.like(word)))
        return self._who[word]


class _Share:
    """How frequent a word is, in the tree and in the lists. The larger share counts."""

    def __init__(self, usual: float) -> None:
        self._usual = usual  # the share of a word about which nothing is known
        self._sources: list[tuple[float, Callable[[str], int]]] = []
        self._rare: dict[str, float] = {}

    def add(self, names: float, count: Callable[[str], int]) -> None:
        """A source with so many names, and how many of them have a word."""
        self._sources.append((names, count))
        self._rare.clear()

    def rare(self, word: str) -> float:
        """1 when every tenth name has this word, 2 when one in a hundred has it."""
        if word not in self._rare:
            self._rare[word] = -log10(max((count(word) + SAMPLE * self._usual) / (names + SAMPLE) for names, count in self._sources))
        return self._rare[word]


# --------------------------------------------------------------------------------------
# The years of a couple
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Span:
    """The first and the last day on which something can have happened."""

    low: int
    high: int


@dataclass(frozen=True)
class Time:
    """What happened to a couple: "birth" of a child, "wedding" or "burial" of one of them. With the days that are possible, and those that are usual."""

    event: str
    possible: Span
    usual: Span
    wedding: Span | None = None  # the wedding of the child, when the act is one


@dataclass(frozen=True)
class _Limits:
    """How many years an event may be away from what the tree knows of the couple."""

    youngest: int
    oldest: dict[str, int]
    wedding: tuple[int, int]  # before and after the wedding
    child: tuple[int, int]  # before and after the birth of the first child. A burial or a birth is counted from the last child
    open: int  # BEF 1690 reaches so many years back, and AFT 1690 so many years on
    married: tuple[int, int]  # age of a child at its wedding, when the tree does not have its birth
    apart: int  # between the weddings of two children


_POSSIBLE = {
    "birth": _Limits(tr.YOUNGEST_MARRIAGE, {role: age + 3 for role, age in tr.OLDEST_CERTAIN.items()}, (10, tr.LONGEST_BIRTH_SPAN + 5), (30, 30), 100, (tr.YOUNGEST_MARRIAGE, 60), 60),
    "wedding": _Limits(tr.YOUNGEST_MARRIAGE, {"father": 80, "mother": 80}, (60, 60), (30, 10), 100, (tr.YOUNGEST_MARRIAGE, 60), 60),
    "burial": _Limits(tr.YOUNGEST_MARRIAGE, dict.fromkeys(("father", "mother"), tr.LONGEST_LIFE), (0, 80), (1, 80), 100, (tr.YOUNGEST_MARRIAGE, 60), 60),
}
_USUAL = {
    "birth": _Limits(tr.YOUNGEST["father"], {"father": 65, "mother": tr.OLDEST["mother"]}, (1, tr.LONGEST_BIRTH_SPAN), (25, 25), 40, (19, 32), 25),
    "wedding": _Limits(14, {"father": 60, "mother": 50}, (3, 3), (20, 1), 40, (19, 32), 25),
    "burial": _Limits(tr.YOUNGEST["father"], {"father": 95, "mother": 95}, (0, 65), (1, 65), 40, (19, 32), 25),
}
SOON = 8  # years from the wedding to the first child that the tree knows, or between the weddings of two children


# --------------------------------------------------------------------------------------
# The tree
# --------------------------------------------------------------------------------------

@dataclass
class Couple:
    """A family of the tree that may be two people of an act. `ids` holds the person for each role."""

    family: gm.Family
    ids: dict[str, str]
    points: float = 0.0
    agree: bool = True  # both people agree in more than a frequent first name, and the tree has no wedding in quite another year
    timed: bool = False  # dates or parents of the tree show that it is the right time
    stranger: str = ""  # the role of whom nothing agrees: no first name, no surname, no parent

    @property
    def score(self) -> float:
        """All points, but never enough for a good hint when only one of the two people agrees."""
        return self.points if self.agree else min(self.points, ENOUGH - EQUAL)


@dataclass
class Hint:
    """What an act may add to the tree."""

    level: str
    text: str = ""
    score: float = 0.0
    people: list[str] = field(default_factory=list)
    about: list[str] = field(default_factory=list)  # those whose event it is, in the tree: the child, the dead, or husband and wife. Not the parents of a child


class _Named:
    """One person of an act, ready to be compared with many people of the tree."""

    def __init__(self, tree: Matcher, act: ai.Act, role: str) -> None:
        self.tree, self.key = tree, act.keys[role]
        self.main = tree.first.who(self.key.first)
        self.own = {word: tree.surname.like(word) for word in self.key.rest}
        self.of_parents = {word: tree.surname.like(word) for word in act.surnames(role) if word not in self.own}
        self.misread = MISREAD if _is_name(self.key) else 0.0  # points for another first name. A name that nobody could read says nothing

    def first(self, pid: str) -> float | None:
        """Points for the first name. A second first name counts against: Ana Maria may be called Maria, but it is seldom."""
        return self.tree.first_share.rare(self.key.first) if pid in self.main else OTHER_NAME if self.tree.named(self.key, pid) else None

    def surname(self, pid: str) -> float:
        """Points for the surnames. Nothing when one side has none."""
        theirs, rare = self.tree.surnames[pid], self.tree.surname_share.rare
        if not theirs or not (self.own or self.of_parents):
            return 0.0
        if same := [word for word, like in self.own.items() if like & theirs]:
            apart = len(same) < len(self.own) and self.tree.has_more(pid, set().union(*self.own.values()))
            return sum(map(rare, same)) - log10(len(self.own)) + (OTHER_NAME if apart else 0.0)
        if same := [word for word, like in self.of_parents.items() if like & theirs]:
            return max(map(rare, same)) - log10(len(self.of_parents)) + (SELDOM if self.own else 0.0)
        return OTHER_NAME


class Matcher:
    """A tree, prepared so that thousands of acts can be compared with it."""

    def __init__(self, raw: bytes) -> None:
        self.tree = gm.parse_tree(raw)
        self.facts = tr.Facts(self.tree, gm.day_of(date.today()))
        self.first, self.second, self.surname = _Words(same_first), _Words(same_first), _Words(_same_surname)
        self.surnames: dict[str, set[str]] = {}
        self._surnames_by_name: dict[str, list[tuple[str, ...]]] = {}
        self.unnamed: set[str] = set()
        for person in self.tree.people.values():
            keys = [key for name in person.names if _is_name(key := gm.name_key(name))]
            self.surnames[person.id] = {word for key in keys for word in (*key.rest, *key.aside)}
            self._surnames_by_name[person.id] = [key.rest for key in keys]
            for key in keys:
                self.first.add(key.first, person.id)
            for word in self.surnames[person.id]:
                self.second.add(word, person.id)
                self.surname.add(word, person.id)
            if not keys:
                self.unnamed.add(person.id)
        self.places = _places(gm.decode_gedcom(raw)[0])
        self.start = -log10(max(SMALL_TREE, len(self.tree.families)))
        self.first_share, self.surname_share, self.place_share = _Share(0.02), _Share(0.005), _Share(0.02)
        often = Counter(word for words in self.places.values() for word in words)
        self.first_share.add((len(self.tree.people) - len(self.unnamed)) / 2, lambda word: len(self.first.who(word)))  # half: a man is compared with men only
        self.surname_share.add(sum(map(bool, self.surnames.values())), lambda word: len(self.surname.who(word)))
        self.place_share.add(len(self.places), often.__getitem__)
        self._married: dict[tuple[bool, str], set[str]] = {}
        self._child_weddings: dict[str, dict[str, list[gm.DateValue]]] = {}

    def count(self, lists: Iterable[ai.ActList]) -> None:
        """A name or a village of many acts says little, also when only few people of the tree have it."""
        acts = [act for one in lists for act in one.acts]
        keys = [key for act in acts for key in act.keys.values()]
        first = Counter(key.first for key in keys if _is_name(key))
        surname = Counter(word for key in keys for word in {ai.without_ending(word) for word in key.rest})
        place = Counter(word for act in acts for word in _place_words(act.place))
        self.first_share.add(first.total() / 2, first.__getitem__)
        self.surname_share.add(sum(bool(key.rest) for key in keys), lambda word: surname[ai.without_ending(word)])
        self.place_share.add(len(acts), place.__getitem__)

    # ---- people and couples ----

    def named(self, key: gm.NameKey, pid: str) -> bool:
        """This person has the first name, in any spelling and also as a second first name."""
        return _is_name(key) and (pid in self.first.who(key.first) or pid in self.second.who(key.first) or any(pid in self.first.who(word) for word in key.rest))

    def has_more(self, pid: str, words: set[str]) -> bool:
        """Every name of this person holds a surname that is not among these words."""
        return all(set(rest) - words for rest in self._surnames_by_name[pid])

    def _families(self, word: str, second: bool = False) -> set[str]:
        """The families in which somebody with this first name, or second first name, is husband or wife."""
        if (second, word) not in self._married:
            people = (self.second if second else self.first).who(word)
            self._married[second, word] = {family.id for pid in people for family in self.facts.marriages[pid]}
        return self._married[second, word]

    def _families_of(self, a: gm.NameKey, b: gm.NameKey) -> set[str]:
        """The families with both first names. For one of the two it may be a second first name."""
        found = self._families(a.first) & self._families(b.first)
        for one, other in ((a, b), (b, a)):
            found |= self._families(one.first) & self._families(other.first, second=True)
            for word in other.rest:
                found |= self._families(one.first) & self._families(word)
        return found

    def _parents_of(self, pid: str) -> dict[str, str]:
        """"father" and "mother" as the tree has them. Somebody without a name does not count."""
        return {part: parent for family in self.facts.homes[pid] for parent, part in self.tree.parents_in(family) if parent not in self.unnamed}

    def _named_twice(self, act: ai.Act, role: str, pid: str) -> list[tuple[str, str]]:
        """The parents that the act and the tree both name: (the column of the act, the person of the tree)."""
        named = _parents_in(act, role)
        return [(named[part], parent) for part, parent in self._parents_of(pid).items() if part in named and _is_name(act.keys[named[part]])]

    def _parents(self, act: ai.Act, role: str, pid: str) -> float:
        """Points for the parents. Another first name counts against, but less when the name was hard to read."""
        points, of_child = 0.0, set(act.keys[role].rest)
        for column, parent in self._named_twice(act, role, pid):
            against = OTHER_NAME / 2 if act.unclear([column]) else OTHER_NAME
            if not self.named(act.keys[column], parent):
                points += against
                continue
            person = _Named(self, act, column)
            points += person.first(parent) or 0.0
            same = [word for word, like in person.own.items() if like & self.surnames[parent]]
            points += max((self.surname_share.rare(word) for word in same if word not in of_child), default=0.0)
            points += against if person.own and self.surnames[parent] and not same else 0.0
        return points

    def _place(self, act: ai.Act, *families: gm.Family, person: str = "") -> float:
        """Up to 1 point for a village that the act and the tree name. A parish or a country that stands everywhere gives nothing."""
        words = _place_words(act.place)
        records = [person, *(record for family in families for record in (family.id, *family.spouses, *self.tree.natural_children(family)))] if words else ()
        return max((min(1.0, self.place_share.rare(word) - 0.5) for record in records for word in words & self.places.get(record, set())), default=0.0)

    def _that_day(self, act: ai.Act, record: gm.Person | gm.Family) -> bool:
        """The tree has this very day for the event of the act."""
        return act.date.exact and any(one.tag in _DAYS.get(act.kind, ()) and one.date and one.date.exact and one.date.low == act.date.low for one in record.events)

    def _same_day(self, act: ai.Act, couple: Couple, event: str) -> bool:
        """The tree has this very day for the couple, or for their child with the first name of the act. Then only the spelling of the other names differs."""
        if event == "wedding":
            return self._that_day(act, couple.family)
        if event == "burial":
            return self._that_day(act, self.tree.people[couple.ids["person"]])
        role = _child_of(couple)
        children = [child for child in self.tree.natural_children(couple.family) if role in act.keys and child in self.first.who(act.keys[role].first)]
        return any(self._that_day(act, record) for child in children if not self._with_somebody_else(act, role, child)
                   for record in (self.facts.marriages[child] if act.kind == "wedding" else [self.tree.people[child]]))

    def _with_somebody_else(self, act: ai.Act, role: str, pid: str) -> bool:
        """This person had another wedding on the day of the act: no name of that husband or wife is in the act. Nobody marries two people on one day."""
        other = next(one for one in ai.PARENTS if one != role)
        if act.kind != "wedding" or other not in act.keys:
            return False
        named = _Named(self, act, other)
        mates = [mate for home in self.facts.marriages[pid] if self._that_day(act, home) for mate in home.spouses if mate != pid and mate not in self.unnamed]
        return bool(mates) and not any(self.named(act.keys[other], mate) or named.surname(mate) > 0 for mate in mates)

    def couples(self, act: ai.Act, roles: tuple[str, str], time: Time) -> list[Couple]:
        """Couples of the tree who may be the two people of an act, the best first."""
        if any(role not in act.keys or not _is_name(act.keys[role]) for role in roles):
            return []
        people = {role: _Named(self, act, role) for role in roles}
        found: dict[str, Couple] = {}
        for family in map(self.tree.families.__getitem__, self._families_of(*(act.keys[role] for role in roles))):
            for pair in permutations((pid for pid in family.spouses if pid in self.surnames), 2):
                couple = self._compared(act, Couple(family, dict(zip(roles, pair))), people, time)
                if couple and (family.id not in found or found[family.id].score < couple.score):
                    found[family.id] = couple
        return _best_first(found.values())

    def _compared(self, act: ai.Act, couple: Couple, people: dict[str, _Named], time: Time, misread: Iterable[str] = ()) -> Couple | None:
        """The couple with its points. None when no surname agrees or the years are impossible. `misread`: the roles that have another first name."""
        first = [people[role].misread if role in misread else people[role].first(pid) for role, pid in couple.ids.items()]
        if None in first:
            return None
        surnames = [people[role].surname(pid) for role, pid in couple.ids.items()]
        day = self._same_day(act, couple, time.event)
        years = SAME_DAY if day else self._years(act, couple.family, time, _child_of(couple)) if max(surnames) > 0 else None
        if years is None:
            return None
        parents = [self._parents(act, role, pid) for role, pid in couple.ids.items()]
        couple.points = self.start + sum(first) + sum(surnames) + sum(parents) + years + self._place(act, couple.family)
        couple.agree = day or years != OTHER_DAY and min(map(sum, zip(first, surnames, parents))) >= 0
        couple.timed = years > 0 or max(parents) >= 1
        return couple

    def _years(self, act: ai.Act, family: gm.Family, time: Time, role: str) -> float | None:
        """Points for the years. None when they are impossible, 0 when the tree has no dates of this couple."""
        possible = self._can_be(family, time)
        if not possible or not act.date.known:
            return None if possible is False else 0.0
        told = family.date("MARR") if time.event == "wedding" else None
        if told and told.exact and act.date.exact:
            return 2 * EQUAL if _close(told, act.date) else -EQUAL if _near(told, act.date) else OTHER_DAY
        if self._married_that_day(act, family, role):
            return DOUBLE_WEDDING
        if not self._can_be(family, time, usual=True):
            return -EQUAL
        first = min((day.high for child in self.tree.natural_children(family) if (day := self._born(child))), default=None)
        near = told or first and first - act.date.low <= _years(SOON) if time.event == "wedding" else time.wedding and self._apart(family, time.wedding) <= _years(SOON)
        return 2 * EQUAL if near else EQUAL

    def _weddings(self, family: gm.Family) -> dict[str, list[gm.DateValue]]:
        """The children of this couple with the dates of their weddings."""
        if family.id not in self._child_weddings:
            dates = {child: [day for home in self.facts.marriages[child] if (day := home.date("MARR"))] for child in self.tree.natural_children(family)}
            self._child_weddings[family.id] = {child: days for child, days in dates.items() if days}
        return self._child_weddings[family.id]

    def _married_that_day(self, act: ai.Act, family: gm.Family, role: str) -> list[str]:
        """The children of this couple who married on the day of this wedding. Brothers and sisters often did that together, but not two of one name."""
        if act.kind != "wedding" or not act.date.exact:
            return []
        namesakes = self.first.who(act.keys[role].first) if role in act.keys else ()
        return [child for child, days in self._weddings(family).items() if child not in namesakes and any(day.exact and day.low == act.date.low for day in days)]

    def _married_about_then(self, act: ai.Act, pid: str) -> gm.Family | None:
        """Another wedding of this person shortly before or after the act. In three real trees with 400 second weddings the shortest sure time between two was 17 months."""
        if act.kind != "wedding" or not act.date.exact:
            return None
        homes = [home for home in self.facts.marriages[pid] if not any(one in self.facts.living for one in home.spouses)]
        near = [(abs(day.low - act.date.low), home.id, home) for home in homes if (day := home.date("MARR")) and day.exact and abs(day.low - act.date.low) <= NEAR]
        return min(near)[-1] if near else None

    def _apart(self, family: gm.Family, wedding: Span) -> int:
        """Days between this wedding and the nearest one of a child."""
        return min((max(day.low - wedding.high, wedding.low - day.high, 0) for days in self._weddings(family).values() for day in days), default=gm.OPEN_HIGH)

    def _born(self, pid: str) -> tr.Window | None:
        """The birth as the tree has it. A date on hold rules nobody out."""
        window = self.facts.born(pid)
        return window if window and not window.held else None

    def _died(self, pid: str) -> tr.Window | None:
        window = self.facts.died(pid)
        return window if window and not window.held else None

    def _can_be(self, family: gm.Family, time: Time, usual: bool = False) -> bool | None:
        """Can this couple have had a child, a wedding or a burial then, or is it `usual`? None when the tree has no date for them."""
        event, when, limits = (time.event, time.usual, _USUAL[time.event]) if usual else (time.event, time.possible, _POSSIBLE[time.event])

        def closed(day: tr.Window | gm.DateValue | None) -> Span | None:
            wide = _years(limits.open)
            return day and Span(max(day.low, day.high - wide) if day.low <= gm.OPEN_LOW else day.low, min(day.high, day.low + wide) if day.high >= gm.OPEN_HIGH else day.high)

        def born(child: str) -> Span | None:
            """The birth, or the years before the first wedding."""
            young, old = map(_years, limits.married)
            weddings = self._weddings(family).get(child, ())
            return closed(self._born(child)) or (Span(min(day.low for day in weddings) - old, min(day.high for day in weddings) - young) if weddings else None)

        tests: list[bool] = []
        for pid, role in self.tree.parents_in(family):
            if birth := closed(self._born(pid)):
                tests.append(when.high >= birth.low + _years(limits.youngest) and when.low <= birth.high + _years(limits.oldest[role]))
            if (died := closed(self._died(pid))) and event != "burial":
                tests.append(when.low <= died.high + LATE_BAPTISM + (tr.POSTHUMOUS_DAYS if role == "father" and event == "birth" else 0))
        if wed := closed(family.date("MARR")):
            before, after = limits.wedding
            tests.append(when.high >= wed.low - _years(before) and when.low <= wed.high + _years(after))
        if births := [day for child in self.tree.natural_children(family) if (day := born(child))]:
            before, after = limits.child
            earliest, latest = min(day.high for day in births), max(day.low for day in births)
            tests.append(when.high >= (earliest if event == "wedding" else latest) - _years(before) and when.low <= earliest + _years(after))
        if time.wedding and self._weddings(family):
            tests.append(self._apart(family, time.wedding) <= _years(limits.apart))
        return all(tests) if tests else None

    def _children(self, family: gm.Family, act: ai.Act, role: str, born: Span) -> list[str]:
        """The children with this first name, the best first. A brother of the same name with other dates does not count.

        In "Rui Tomé" the second word is mostly the father's name, so a second first name counts only on the day of the birth.
        """
        found = []
        for child in self.tree.natural_children(family) if role in act.keys else ():
            window = self._born(child)
            wed = [day for home in self.facts.marriages[child] if (day := home.date("MARR"))]
            if child not in self.first.who(act.keys[role].first) and not (self.named(act.keys[role], child) and self._same_birth(act, child)):
                continue
            if window and (window.low > born.high + NEAR or window.high < born.low - NEAR) or self._with_somebody_else(act, role, child):
                continue
            if act.kind != "burial" or all(day.low <= act.date.high for day in wed):
                found.append((window is None, abs(window.high - act.date.low) if window and act.kind == "baptism" else 0, child))
        return [child for *_, child in sorted(found)]

    def _alive(self, act: ai.Act, pid: str) -> bool:
        """The tree has a date for this person, and none that speaks against the time of the act."""
        born, died = self._born(pid), self._died(pid)
        weddings = [day for family in self.facts.marriages[pid] if (day := family.date("MARR"))]
        tests = [act.date.high >= born.low and act.date.low <= born.high + _years(tr.LONGEST_LIFE)] if born else []
        tests += [act.date.low <= died.high + NEAR] if died else []
        tests += [act.date.high >= day.low - _years(60) and act.date.low <= day.high + _years(80) for day in weddings]
        return bool(tests) and all(tests)

    def _people(self, act: ai.Act, role: str, least: float = 0.0) -> dict[str, float]:
        """People of the tree with the first name and a surname of this person, with their points. A name that many people have is left out."""
        if not _is_name(act.keys[role]):
            return {}
        person = _Named(self, act, role)
        found = {pid: self.start + (person.first(pid) or 0.0) + person.surname(pid) for pid in person.main & set().union(*map(self.surname.who, act.surnames(role)))}
        return {pid: found[pid] for pid in sorted(found) if found[pid] >= least}

    # ---- one act ----

    def hint(self, act: ai.Act) -> Hint:
        """The best explanation of an act. A short form with two senses is tried in both."""
        best = self._explain(act)
        for other, words in act.other_readings:
            best = self._either(best, self._explain(other), f"{' and '.join(words)}. Compare it with sure words of the same hand.")
        return best

    @staticmethod
    def _either(first: Hint, second: Hint, told: str) -> Hint:
        """Two answers for two senses of one short form. Where the second sense is needed, or fits nearly as well, only the page can decide."""
        better = second.score > first.score or first.level == NOBODY
        if second.level == NOBODY or first.level == KNOWN or not better and {*second.people} == {*first.people}:
            return first
        if second.level == KNOWN:  # the same day, and the names fit
            return replace(second, text=f"{second.text} {told}")
        if better and (first.level == NOBODY or second.score - first.score >= EQUAL or {*second.people} == {*first.people}):
            return replace(second, level=POSSIBLE, text=f"{told} So read, this fits: {second.text}")
        if second.score >= min(first.score - EQUAL, ENOUGH):
            people = list(dict.fromkeys((*first.people, *second.people)))
            return replace(first, level=POSSIBLE, text=f"{first.text} {told} So read, this fits as well: {second.text}", people=people)
        return first

    def _explain(self, act: ai.Act) -> Hint:
        """`nobody` when no couple and no child with parents of the tree fits."""
        strong = {"wedding": (self._wedding, self._married_again, self._child_of_known_parents), "burial": (self._widowed, self._child)}.get(act.kind, (self._child,))
        weak = {"wedding": (), "burial": (self._one_parent, self._one_name)}.get(act.kind, (self._one_parent,))
        found = [hint for way in strong if (hint := way(act))] or [hint for way in weak if (hint := way(act))]
        if not found:
            return self._nobody(act)
        good = [hint for hint in found if hint.score >= ENOUGH]  # the couple itself goes before the parents of one of them
        return good[0] if good else max(found, key=lambda hint: hint.score)

    def _judge(self, act: ai.Act, couples: list[Couple]) -> tuple[Couple | None, str, str]:
        """(the best couple, level, a sentence about others that fit as well)."""
        if not couples or couples[0].score < LEAST:
            return None, "", ""
        best, *others = couples
        equal = [couple for couple in others if round(best.score - couple.score, 6) < EQUAL]
        copies = [couple for couple in equal if self._entered_twice(best.family, couple.family)]
        rivals = [couple for couple in equal if couple not in copies]
        more = f" and {len(rivals) - FEW} more" if len(rivals) > FEW else ""
        told = f" The tree may have this couple twice, also as {'; '.join(map(self._show, copies[:FEW]))}." if copies else ""
        told += f" These fit as well: {'; '.join(map(self._show, rivals[:FEW]))}{more}." if rivals else ""
        needed = ENOUGH + (UNSURE if act.unclear(best.ids) else 0.0)
        return best, PROBABLE if best.score >= needed and best.timed and not rivals else POSSIBLE, told

    def _entered_twice(self, a: gm.Family, b: gm.Family) -> bool:
        """Two couples with the same names, and one exact day in both: of the wedding, or of a birth or a death of two people with one first name."""
        def days(family: gm.Family, other: gm.Family) -> set[tuple[str, str, int]]:
            people = {*family.spouses, *family.children} - {*other.spouses, *other.children}
            records = [("", family), *((self.tree.people[pid].key.first, self.tree.people[pid]) for pid in people if pid in self.tree.people)]
            return {(name, _KIND[one.tag], one.date.low) for name, record in records for one in record.events if one.tag in _KIND and one.date and one.date.exact}

        return bool(days(a, b) & days(b, a))

    def _show(self, couple: Couple) -> str:
        return f"{self.facts.show(*couple.ids.values())} ({couple.family.id})"

    @staticmethod
    def _hint(level: str, couple: Couple, news: str, text: str, *people: str, about: Iterable[str] = ()) -> Hint:
        """An act without news stands in the tree already. The question about another couple is asked once."""
        first, *rest = text.split(ANOTHER)
        text = f"{first} {ANOTHER if rest else ''} {' '.join(rest)}"
        return Hint(level if news or couple.score < ENOUGH or not couple.timed else KNOWN, " ".join(text.split()), couple.score, list(dict.fromkeys((*couple.ids.values(), *people))), list(about))

    def _wedding(self, act: ai.Act) -> Hint | None:
        return self._wedding_of(act, self.couples(act, ("person", "partner"), _on_the_day(act, "wedding")))

    def _wedding_of(self, act: ai.Act, couples: list[Couple]) -> Hint | None:
        """The couple stands in the tree. What does the act add?"""
        best, level, others = self._judge(act, couples)
        if not best:
            return None
        news = [self._name_news(act, role, pid, best.stranger) for role, pid in best.ids.items()]
        news += [self._date_news("wedding", best.family.date("MARR"), act, *best.ids.values())]
        news += [self._parent_news(act, role, pid) for role, pid in best.ids.items() if role != best.stranger]
        told = " ".join(filter(None, news))
        return self._hint(level, best, told, f"The wedding of {self._show(best)}. {told}{others}", about=best.ids.values())

    def _married_again(self, act: ai.Act) -> Hint | None:
        """The remark names the dead husband or wife of one of the two, and that couple stands in the tree."""
        for role, dead in act.late:
            if role not in act.keys:
                continue
            father, mother = (act.names[parent] for parent in ai.PARENTS[role])
            first = replace(act, kind="other", names=dict.fromkeys(ai.NAMES, "") | {"person": act.names[role], "partner": dead, "father": father, "mother": mother})
            couples = self.couples(first, ("person", "partner"), _on_the_day(act, "burial"))
            best, level, others = self._judge(first, [couple for couple in couples if self._outlived(couple, act)])
            if best:
                pid = best.ids["person"]
                later = [other for family in self.facts.marriages[pid] if family is not best.family for other in family.spouses if other != pid]
                told = f"The tree has {f'another marriage of this person, with {self.facts.show(*later)}' if later else 'no other marriage of this person'}. {self._parent_news(first, 'person', pid)}"
                return self._hint(level, best, "new", f"A later wedding: the act names {dead} as the dead {'wife' if role == 'person' else 'husband'} of {act.names[role]}, and the tree has the couple {self._show(best)}. {told}{others}")
        return None

    def _outlived(self, couple: Couple, act: ai.Act) -> bool:
        """As far as the tree knows, one of the two was dead at the time of the act and the other was not."""
        alive, dead = (self._died(couple.ids[role]) for role in ("person", "partner"))
        return not (dead and dead.low > act.date.high or alive and alive.high < act.date.low)

    def _with_child(self, act: ai.Act, role: str, couples: list[Couple], born: Span) -> list[Couple]:
        """Among couples of the same names the one that has such a child goes first. A rare name says more, but not that of a child who married somebody else."""
        for couple in couples:
            if children := self._children(couple.family, act, role, born):
                free = act.kind != "wedding" or not all(self.facts.marriages[child] for child in children)
                couple.points += max(EQUAL, self.first_share.rare(act.keys[role].first) - log10(len(couple.family.children)) if free else 0.0)
        return _best_first(couples)

    def _misread(self, act: ai.Act, role: str, family: gm.Family) -> list[Couple]:
        """Weddings of the children of this family that the act may mean, although one first name differs.

        Either the tree has the very day, or the child has the right name and the other one the surname or the parents of the act.
        Two other first names on one day are the wedding of a brother or a sister: they often married together.
        """
        found, other = [], next(one for one in ai.PARENTS if one != role)
        people = {one: _Named(self, act, one) for one in ai.PARENTS} if other in act.keys else {}
        for child, home in ((child, home) for child in self.tree.natural_children(family) if people for home in self.facts.marriages[child]):
            day = self._that_day(act, home)
            for pid in (pid for pid in home.spouses if pid != child and pid in self.surnames):
                ids = {role: child, other: pid}
                wrong = [one for one in ids if not self.named(act.keys[one], ids[one])]
                surname, parents = people[other].surname(pid), self._parents(act, other, pid)
                alone = surname + parents + (people[other].misread if other in wrong else 0.0)
                fits = wrong == [other] and (day or alone >= 0) or wrong == [role] and day and alone >= 0
                if fits and (child, _HUSBAND[role]) in self.tree.parents_in(home) and (couple := self._compared(act, Couple(home, ids), people, _on_the_day(act, "wedding"), wrong)):
                    couple.stranger = other if other in wrong and max(surname, parents) <= 0 else ""
                    couple.agree = couple.timed = day and not couple.stranger or alone >= ENOUGH
                    found.append(couple)
        return _best_first(found)

    def _child_of_known_parents(self, act: ai.Act) -> Hint | None:
        """The couple is new, but the parents of the husband or of the wife stand in the tree."""
        parts, time = [], _parents_time(act)
        for role, who in (("person", "husband"), ("partner", "wife")):
            couple, level, others = self._judge(act, self._with_child(act, role, self.couples(act, ai.PARENTS[role], time), time.possible))
            if not couple or role not in act.keys:
                continue
            weddings = self._misread(act, role, couple.family)
            if hint := self._wedding_of(act, weddings):
                if not weddings[0].stranger:
                    return hint
                parts.append((_ORDER.index(hint.level), -hint.score, weddings[0], hint.text))
                continue
            children = self._children(couple.family, act, role, time.possible)
            soon = {child: home for child in children if (home := self._married_about_then(act, child))}
            children = [child for child in children if child not in soon] or children
            married = [other for child in children for family in self.facts.marriages[child] for other in family.spouses if other != child]
            told = f"{' or '.join(map(self.facts.show, children))}, child of" if children else "a child, not in the tree yet, of"
            now = f" The tree has {f'another marriage, with {self.facts.show(*married)}' if married else 'no marriage of this child'}." if children else ""
            together = [child for child in self._married_that_day(act, couple.family, role) if child not in children]
            now += f" On the same day {self.facts.show(*together)} married, another child of this couple." if together else ""
            if children and children[0] in soon:
                level = _ORDER[max(_ORDER.index(level), _ORDER.index(POSSIBLE))]
                home = soon[children[0]]
                other = self.facts.show(*(pid for pid in home.spouses if pid != children[0]))
                now += f" The wedding with {other or 'an unknown partner'} was {self.facts.wedding(home)}, and nobody marries somebody else so soon. Is this a namesake, or is a date or a name wrong? Compare the parents and the village."
            parts.append((_ORDER.index(level), -couple.score, couple, f"The {who} is {told} {self._show(couple)}.{now}{others}"))
        parts.sort(key=lambda part: part[:2])
        text = " ".join(told if rank == parts[0][0] else f"Less sure: {told}" for rank, _, _, told in parts)
        return self._hint(_ORDER[parts[0][0]], parts[0][2], "new", text) if parts else None

    def _child(self, act: ai.Act) -> Hint | None:
        """A child with both parents: a baptism, a confirmation, or the burial of somebody whose parents are named."""
        born = _born(act)
        best, level, others = self._judge(act, self._with_child(act, "person", self.couples(act, ("father", "mother"), born), born.possible))
        if not best:
            return None
        if "person" not in act.keys or not _is_name(act.keys["person"]):
            return self._hint(POSSIBLE, best, "new", f"A child of {self._show(best)}. The list has no name of the child that can be compared.{others}")
        children = self._children(best.family, act, "person", born.possible)
        if len(children) > 1 and act.kind != "baptism":
            return self._hint(POSSIBLE, best, "which", f"One of these children of {self._show(best)}: {self._cards(children)}. Which of them is it?{others}", *children)
        if children:
            news = self._life_news(act, children[0])
            return self._hint(level, best, news, f"{self.facts.show(children[0])}, child of {self._show(best)}. {news}{others}", children[0], about=children[:1])
        same = [child for child in self.tree.natural_children(best.family) if child in self.first.who(act.keys["person"].first)]
        other = f" They have another child of this name: {self._cards(same)}." if same else ""
        return self._hint(level, best, "new", f"A child, not in the tree yet, of {self._show(best)}.{other}{others}")

    def _one_parent(self, act: ai.Act) -> Hint | None:
        """Only one of the parents agrees, or is known. Then the child must stand in the tree with that parent."""
        named, born, found = _parents_in(act, "person"), _born(act), []
        for role in named.values() if "person" in act.keys else ():
            for pid, points in self._people(act, role, least=-SAME_DAY).items():
                for family in self.facts.marriages[pid]:
                    if self._can_be(family, born) is False:
                        continue
                    children = self._children(family, act, "person", born.possible)
                    if len(named) > 1 and any(other != pid and other not in self.unnamed for other in family.spouses):
                        children = [child for child in children if self._same_birth(act, child)]  # the other parent has another name
                    for child in children[:1]:
                        points += self.first_share.rare(act.keys["person"].first) + (SAME_DAY if self._same_birth(act, child) else 0.0)
                        found.append((-points, child, pid, Couple(family, {role: pid}, points, timed=self._same_birth(act, child))))
        if not found or -min(one[0] for one in found) < LEAST:
            return None
        _, child, pid, couple = min(found, key=lambda one: one[:3])
        news = " ".join(filter(None, (self._life_news(act, child), self._parent_news(act, "person", child))))
        return self._hint(POSSIBLE, couple, news, f"{self.facts.show(child)}, child of {self.facts.show(pid)}. {news}", child, about=[child])

    def _same_birth(self, act: ai.Act, pid: str) -> bool:
        born = self._born(pid)
        return bool(born and act.date.exact and act.kind == "baptism" and abs(act.date.low - born.high) <= LATE_BAPTISM)

    def _widowed(self, act: ai.Act) -> Hint | None:
        """The burial of a husband or a wife."""
        couples = self.couples(act, ("person", "partner"), _on_the_day(act, "burial"))
        for couple in couples:
            couple.points += OTHER_DAY if self._died_then(act, couple.ids["person"]) is False else 0.0
        best, level, others = self._judge(act, _best_first(couples))
        if not best:
            return None
        dead = best.ids["person"]
        news = " ".join(filter(None, (self._life_news(act, dead), self._parent_news(act, "person", dead))))
        if self._died_then(act, dead) is False:
            level, news = POSSIBLE, f"{news} This may be another couple with the same names."
        who = {"father": "husband", "mother": "wife"}[dict(self.tree.parents_in(best.family))[dead]]
        return self._hint(level, best, news, f"{self.facts.show(dead)}, {who} of {self.facts.show(best.ids['partner'])} ({best.family.id}). {news}{others}", about=[dead])

    def _died_then(self, act: ai.Act, pid: str) -> bool | None:
        """Does the death in the tree fit this burial? None when the tree has none."""
        told = self._died(pid)
        return None if not told or not act.date.known else act.date.low - told.high <= NEAR and told.low - act.date.high <= NEAR

    def _one_name(self, act: ai.Act) -> Hint | None:
        """A burial that names nobody else. The name, the village and the years must do, so it is a hint only when few people fit."""
        if list(act.keys) != ["person"]:
            return None
        found = {pid: points for pid, points in self._people(act, "person", least=-SAME_DAY).items() if self._alive(act, pid) and self._died_then(act, pid) is not False}
        that_day = [pid for pid in found if act.date.exact and not self._life_news(act, pid)]
        village = {pid: self._place(act, *self.facts.marriages[pid], person=pid) for pid in found}
        fitting = that_day or [pid for pid, points in found.items() if points + village[pid] >= 0]
        if not 0 < len(fitting) <= FEW:
            return None
        news = "Which of them is it?" if len(fitting) > 1 else self._life_news(act, fitting[0])
        facts = f"{'the name, the village' if any(village[pid] > 0 for pid in fitting) else 'the name'} and the {'day' if that_day else 'years'}"
        return Hint(POSSIBLE if news else KNOWN, f"Only {facts} fit: {self.facts.show(*fitting)}. {news}".strip(), LEAST, fitting, fitting if len(fitting) == 1 else [])

    def _nobody(self, act: ai.Act) -> Hint:
        """No couple fits. A single name may still be somebody of the tree, for example in a second marriage."""
        fitting = sorted({pid for role in act.keys for pid in self._people(act, role) if self._alive(act, pid)})
        text = f"Only one name of the act fits: {self.facts.show(*fitting)}." if 0 < len(fitting) <= FEW else ""
        return Hint(NOBODY, text, self.start + bool(text), fitting if text else [])

    # ---- what the act adds ----

    def _cards(self, ids: list[str]) -> str:
        dates = {pid: self.facts.when(pid, day.text) for pid in ids if (day := self.facts.born(pid))}
        return "; ".join(f"{self.facts.show(pid)}, {dates.get(pid, 'no birth date')}" for pid in ids)

    def _name_news(self, act: ai.Act, role: str, pid: str, stranger: str) -> str:
        """The first name of the act when it is not the one of the tree."""
        who = "husband" if role == "person" else "wife"
        if role == stranger:
            return f"The act of that very day calls the {who} {act.names[role]}, and no part of this name agrees. Did a namesake marry on the same day, or is the name in the tree wrong? Compare the parents and the village."
        if not _is_name(act.keys[role]):
            return f"The list has no first name of the {who}. Look for it on the page."
        return "" if self.named(act.keys[role], pid) else f"The act calls the {who} {act.names[role]}. Was a first name misread, or is it another marriage?"

    def _date_news(self, what: str, told: gm.DateValue | None, act: ai.Act, *people: str, missing: str = "") -> str:
        """What the act says about a date that the tree does not have in this form. "" when both say the same."""
        if not act.date.known:
            return ""
        if not told:
            return f"The tree has no date of the {missing or what}."
        same = told.low <= act.date.high and act.date.low <= told.high
        if same and (told.exact or not act.date.exact):
            return ""
        if any(pid in self.facts.living for pid in people):
            return f"The tree has another date of the {what}. It is hidden, because somebody may be living."
        if same:
            return f"The tree has only {told.raw} for the {what}."
        why = "One of the two dates may be misread." if _near(told, act.date) else ANOTHER if what == "wedding" else ""
        return f"The tree has {told.raw} for the {what}. {why}".strip()

    def _life_news(self, act: ai.Act, pid: str) -> str:
        person = self.tree.people[pid]
        birth, baptism, death, burial = (person.date(*tags) for tags in (("BIRT",), ("BAPM", "CHR"), ("DEAT",), ("BURI", "CREM")))
        if act.kind == "burial":
            if not burial and _soon_after(death, act.date, SOON_BURIED):
                return ""
            return self._date_news("burial" if burial else "death", burial or death, act, pid, missing="death or the burial")
        if act.word == "birth":
            return self._date_news("birth", birth, act, pid)
        if act.kind == "baptism":
            if not baptism and _soon_after(birth, act.date, LATE_BAPTISM):
                return ""
            return self._date_news("baptism" if baptism else "birth", baptism or birth, act, pid, missing="birth or the baptism")
        if act.kind == "confirmation":
            return "" if person.has("CONF") else "The tree does not have this confirmation."
        return "The list calls this act \"other\". Read what it says."

    def without_source(self, act: ai.Act, hint: Hint) -> list[str]:
        """Dates of the people of this act on its very day that cite no source, neither at the event nor at the record. The act is probably where they come from.

        A mother often died with her newborn child, so the burial of the child must not become the source of her death.
        """
        if not act.date.exact:
            return []
        people = [pid for pid in hint.about if pid in self.tree.people]
        if act.kind == "wedding":
            couples = {family.id: family for pid in people for family in self.facts.marriages[pid] if len({*family.spouses} & {*people}) > 1}
            records = [(f"{self.facts.show(*family.spouses)} ({family.id})", family) for family in couples.values()]
        else:
            records = [(self.facts.show(pid), self.tree.people[pid]) for pid in people]
        found = []
        for who, record in records:
            that_day = [event for event in record.events if event.tag in _DAYS.get(act.kind, ()) and event.date and event.date.exact and event.date.low == act.date.low]
            if that_day and not record.cited and not any(event.cited for event in that_day):
                found += [f"{who}, {_DAY_NAMES[tag]} {act.date.raw}{_earlier(tag, act)}" for tag in dict.fromkeys(event.tag for event in that_day)]
        return found

    def _parent_news(self, act: ai.Act, role: str, pid: str) -> str:
        """What the act says about the parents of a person when the tree has none, only one, or other ones."""
        named, held, who = _parents_in(act, role), self._parents_of(pid), self.facts.show(pid)
        if not named:
            return ""
        if not held:
            such, level, _ = self._judge(act, self.couples(act, ai.PARENTS[role], _parents_time(act)))
            known = f" The tree has such a couple: {self._show(such)}." if such and level == PROBABLE else ""
            return f"The tree has no parents of {who}. The act names {act.parents_of(role)}.{known}"
        if missing := [part for part in named if part not in held]:
            return f"The tree has no {missing[0]} of {who}. The act names {act.names[named[missing[0]]]}."
        if any(not self.named(act.keys[column], parent) for column, parent in self._named_twice(act, role, pid)):
            return f"The tree has other parents of {who}: {self.facts.show(*held.values())}. The act names {act.parents_of(role)}. {ANOTHER}"
        return ""


def _earlier(tag: str, act: ai.Act) -> str:
    """A baptism and a burial give their own day, not that of the birth or of the death."""
    what = {"BIRT": "birth", "DEAT": "death"}.get(tag)
    return f". The act is a {act.kind}, so the {what} may be earlier" if what and act.word != what else ""


def _best_first(couples: Iterable[Couple]) -> list[Couple]:
    return sorted(couples, key=lambda couple: (-couple.score, -couple.points, couple.family.id))


def _child_of(couple: Couple) -> str:
    """Whose parents these two would be: of the "person" of the act, or of the "partner"."""
    return "person" if "father" in couple.ids else "partner"


def _places(text: str) -> dict[str, set[str]]:
    """The words of all places in each record."""
    found: dict[str, set[str]] = defaultdict(set)
    owner = ""
    for line in text.splitlines():
        if line.startswith("0 "):
            owner = line.split(" ", 2)[1]
        elif place := _PLACE_LINE.match(line):
            found[owner] |= _place_words(place[1])
    return dict(found)


def _parents_in(act: ai.Act, role: str) -> dict[str, str]:
    """"father" and "mother" of a person, with the column of the act that names them."""
    return {part: name for name in ai.PARENTS.get(role, ()) if name in act.keys for part in ("father", "mother") if name.endswith(part)}


def _on_the_day(act: ai.Act, event: str) -> Time:
    day = Span(act.date.low, act.date.high)
    return Time(event, day, day)


def _born(act: ai.Act) -> Time:
    """When the person of a baptism, a burial or another act can have been born."""
    born = Span(act.date.low - {"burial": _years(90), "baptism": LATE_BAPTISM}.get(act.kind, _years(30)), act.date.high)
    return Time("birth", born, born)


def _parents_time(act: ai.Act) -> Time:
    """When the parents named in an act had this child: long before its wedding."""
    if act.kind != "wedding":
        return _born(act)
    possible = Span(act.date.low - _years(70), act.date.high - _years(tr.YOUNGEST_MARRIAGE))
    return Time("birth", possible, Span(act.date.low - _years(tr.LONGEST_GENERATION), act.date.high - _years(tr.YOUNGEST_GENERATION)), Span(act.date.low, act.date.high))


# --------------------------------------------------------------------------------------
# All lists, and the list of empty searches
# --------------------------------------------------------------------------------------

@dataclass
class Match:
    acts: ai.ActList
    act: ai.Act
    hint: Hint
    no_source: list[str] = field(default_factory=list)  # dates of the tree on this very day that cite nothing


def match(tree: Matcher, lists: Iterable[ai.ActList]) -> list[Match]:
    """A hint for each act, the best first. Acts of the last 110 years are not compared, because living people stand in them."""
    lists = [*lists]
    tree.count(lists)
    found = [Match(acts, act, Hint(HIDDEN) if acts.recent(act) else tree.hint(act)) for acts in lists for act in acts.acts]
    for one in found:
        one.no_source = tree.without_source(one.act, one.hint)
    return sorted(found, key=lambda one: -one.hint.score)


_PICTURES = re.compile(r"\b(?:pictures?|images?|imagens?)\s*m?0*(\d{1,5})\s*(?:-|–|to|a)\s*m?0*(\d{1,5})", re.IGNORECASE)
_SETTLED = re.compile(r"\b(?:corrected|corrigid[oa]|found later|withdrawn)\b", re.IGNORECASE)
_KIND_NAMED = {
    "baptism": re.compile(r"\b(?:bapti|bati[sz]|bauti|christen|birth|nascimento)", re.IGNORECASE),
    "wedding": re.compile(r"\b(?:wedding|marriage|casamento|matrim)", re.IGNORECASE),
    "burial": re.compile(r"\b(?:burial|death|[oó]bito|enterr|sepult)", re.IGNORECASE),
    "confirmation": re.compile(r"\b(?:confirm|crisma)", re.IGNORECASE),
}


@dataclass
class EmptySearch:
    """A row that says "not found", and acts of a list that it should have found."""

    entry: vl.Entry
    found: list[tuple[ai.ActList, ai.Act]]


def wrong_empty_searches(files: vl.VaultFiles, lists: list[ai.ActList]) -> tuple[list[EmptySearch], int]:
    """(rows that a list contradicts, number of rows about these books that name nobody and cannot be compared)."""
    wrong, unclear = [], 0
    for entry in files.empty_searches(lambda text: not _SETTLED.search(text)):
        books = [acts for acts in lists if vl.Register(acts.book).named_in(entry.text)]
        cells = entry.text.strip().strip("|").split("|")
        row = "|".join(cells[:-1] if len(cells) > 4 else cells)  # the last column says what the search does not rule out
        for acts in books:
            row = row.replace(acts.book, " ")
        people = [key for name in ai.WRITTEN_NAME.findall(row) if (key := ai.written(name)).usable]
        unclear += bool(books) and not people
        if books and people and (found := _left_out(row, people, books)):
            wrong.append(EmptySearch(entry, found))
    return wrong, unclear


def _left_out(row: str, people: list[gm.NameKey], books: list[ai.ActList]) -> list[tuple[ai.ActList, ai.Act]]:
    """Acts with these people in the years, the pictures and the kinds of act of the search."""
    years, pictures = vl.year_range(row), _PICTURES.search(row)
    kinds = {kind for kind, pattern in _KIND_NAMED.items() if pattern.search(row)}
    good, as_parent = [], []
    for acts in books:
        for act in acts.acts:
            if years and not ai.in_years(act, years) or pictures and not int(pictures[1]) <= act.picture <= int(pictures[2]) or kinds and act.kind not in kinds:
                continue
            fits = ai.fits(people, act)
            if 3 in fits and sum(level > 1 for level in fits) > 1 or any(ai.fit(person, act, role) == 3 for person in people for role in ai.PARENTS):
                good.append((acts, act))
            elif len(people) == 1 and 3 in fits:
                as_parent.append((acts, act))
    return good or (as_parent if len(as_parent) <= FEW else [])  # a frequent name of a father or mother proves nothing
