#!/usr/bin/env python3
"""Compare lists of acts with a family tree. `archivist acts match` prints the result. It changes nothing.

An act is compared as a whole: both people of a wedding, a child with both parents, a dead person with husband, wife or
parents. The first names must be the same in any spelling, a surname must agree, and the years must be possible.
One equal name alone is no hint. Whoever uses a hint opens the page first, because the list may be misread.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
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
ENOUGH = 3  # points that make a hint probable: two surnames, or one surname and the place
NEAR = 400  # days: two dates this close may be one date that somebody misread
FEW = 3  # more people than this with one name say nothing
LATE_BAPTISM, SOON_BURIED = tr.LATE_BAPTISM_DAYS, 5  # days after the birth, days after the death
_PLACE_LINE = re.compile(r"\s*\d+\s+PLAC\s+(.+)")


def _years(number: float) -> int:
    return int(number * gm.YEAR)


def _place_words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{3,}", gm.strip_accents(text).lower())) - gm.PARTICLES


def _near(a: gm.DateValue, b: gm.DateValue) -> bool:
    """Close enough for a misread date: about a year, or the same day and month in another year."""
    return abs(a.low - b.low) <= NEAR or bool(a.ymd and b.ymd and a.ymd[1:] == b.ymd[1:])


def _soon_after(told: gm.DateValue | None, day: gm.DateValue, days: int) -> bool:
    return bool(told and told.exact and day.exact and 0 <= day.low - told.low <= days)


def _is_name(key: gm.NameKey) -> bool:
    """A first name that can be compared, not "Unknown" or a single letter."""
    return len(key.first) > 1 and key.first not in gm.UNKNOWN_WORDS and not key.nobody


# --------------------------------------------------------------------------------------
# Names in any spelling
# --------------------------------------------------------------------------------------

def _same_first(a: str, b: str) -> bool:
    """One first name in two spellings. Francisco and Francisca are two people."""
    return a == b or (a[-1] == "a") == (b[-1] == "a") and gm.alike(a, b)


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


# --------------------------------------------------------------------------------------
# The tree
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Span:
    """The first and the last day on which something can have happened."""

    low: int
    high: int


@dataclass
class Couple:
    """A family of the tree that may be two people of an act. `ids` holds the person for each role."""

    family: gm.Family
    ids: dict[str, str]
    score: int = 0
    dated: bool = False  # dates of the tree, or the names of the parents, show that it is the right time


@dataclass
class Hint:
    """What an act may add to the tree."""

    level: str
    text: str = ""
    score: int = 0
    people: list[str] = field(default_factory=list)


class Matcher:
    """A tree, prepared so that thousands of acts can be compared with it."""

    def __init__(self, raw: bytes) -> None:
        self.tree = gm.parse_tree(raw)
        self.facts = tr.Facts(self.tree, gm.day_of(date.today()))
        self.first, self.second, self.surname = _Words(_same_first), _Words(_same_first), _Words(_same_surname)
        self.surnames: dict[str, set[str]] = {}
        self.unnamed: set[str] = set()
        for person in self.tree.people.values():
            keys = [key for name in person.names if _is_name(key := gm.name_key(name))]
            self.surnames[person.id] = {word for key in keys for word in (*key.rest, *key.aside)}
            for key in keys:
                self.first.add(key.first, person.id)
            for word in self.surnames[person.id]:
                self.second.add(word, person.id)
                self.surname.add(word, person.id)
            if not keys:
                self.unnamed.add(person.id)
        self.many = max(20, len(self.tree.people) // 50)  # a surname that more people have says little
        self.places = _rare_places(gm.decode_gedcom(raw)[0])
        self._named: dict[tuple[str, ...], set[str]] = {}
        self._married: dict[tuple[str, ...], set[str]] = {}
        self._days: dict[tuple[str, str], set[int]] = {}

    # ---- people and couples ----

    def named(self, key: gm.NameKey) -> set[str]:
        """Everybody with this first name, in any spelling and also as a second first name."""
        if not _is_name(key):
            return set()
        if key.words not in self._named:
            second = (self.first.who(word) for word in key.rest)
            self._named[key.words] = self.first.who(key.first).union(self.second.who(key.first), *second)
        return self._named[key.words]

    def _families(self, key: gm.NameKey) -> set[str]:
        """The families in which somebody with this first name is husband or wife."""
        if key.words not in self._married:
            self._married[key.words] = {family.id for pid in self.named(key) for family in self.facts.marriages[pid]}
        return self._married[key.words]

    def _surnames_like(self, act: ai.Act, role: str) -> set[str] | None:
        """The surnames of the tree that agree with those of this person. None when the act gives no surname."""
        words = act.surnames(role)
        return set().union(*(self.surname.like(word) for word in words)) if words else None

    def _agree(self, like: set[str] | None, pid: str) -> int:
        """2: a surname agrees. 1: it agrees, but very many people have it. 0: one side has none. -1: they differ."""
        theirs = self.surnames[pid]
        if like is None or not theirs:
            return 0
        same = theirs & like
        return -1 if not same else 2 if min(len(self.surname.people[word]) for word in same) <= self.many else 1

    def _parents_of(self, pid: str) -> dict[str, str]:
        """"father" and "mother" as the tree has them. Somebody without a name does not count."""
        return {part: parent for family in self.facts.homes[pid] for parent, part in self.tree.parents_in(family) if parent not in self.unnamed}

    def _parents(self, act: ai.Act, role: str, pid: str) -> int:
        """2: the act and the tree name the same parents. -4: other ones. 0: one of the two does not say."""
        named = _parents_in(act, role)
        compared = [parent in self.named(act.keys[named[part]]) for part, parent in self._parents_of(pid).items() if part in named]
        return 0 if not compared else 2 if all(compared) else -4

    def _place(self, act: ai.Act, family: gm.Family) -> int:
        words = _place_words(act.place)
        records = [family.id, *family.spouses, *self.tree.natural_children(family)] if words else ()
        return int(any(words & self.places.get(record, set()) for record in records))

    def _same_day(self, act: ai.Act, family: gm.Family, event: str) -> int:
        """3 when the tree has this very day for this family. Then only the spelling of the names differs."""
        if not act.date.exact:
            return 0
        if (family.id, event) not in self._days:
            people = {"birth": self.tree.natural_children(family), "burial": family.spouses, "wedding": []}[event]
            tags = {"birth": ("BIRT", "BAPM", "CHR"), "burial": ("DEAT", "BURI", "CREM"), "wedding": ("MARR",)}[event]
            events = [*family.events, *(one for pid in people if pid in self.tree.people for one in self.tree.people[pid].events)]
            self._days[family.id, event] = {one.date.low for one in events if one.tag in tags and one.date and one.date.exact}
        return 3 if act.date.low in self._days[family.id, event] else 0

    def couples(self, act: ai.Act, roles: tuple[str, str], when: Span, event: str) -> list[Couple]:
        """Couples of the tree who may be the two people of an act, the best first."""
        if any(role not in act.keys for role in roles):
            return []
        first, second = (self.named(act.keys[role]) for role in roles)
        like = {role: self._surnames_like(act, role) for role in roles}
        main = {role: self.first.who(act.keys[role].first) for role in roles}
        found: dict[str, Couple] = {}
        for family in map(self.tree.families.__getitem__, set.intersection(*(self._families(act.keys[role]) for role in roles))):
            for pair in ((a, b) for a in family.spouses for b in family.spouses if a != b and a in first and b in second):
                couple = Couple(family, dict(zip(roles, pair)), self._same_day(act, family, event))
                couple.score += sum(self._agree(like[role], pid) - (pid not in main[role]) for role, pid in couple.ids.items())
                if couple.score < -1 or (fits := self._can_be(family, when, event)) is False:
                    continue
                parents = [self._parents(act, role, pid) for role, pid in couple.ids.items()]
                couple.dated = bool(fits) and act.date.known or max(parents) > 0
                couple.score += self._place(act, family) + sum(parents)
                if family.id not in found or found[family.id].score < couple.score:
                    found[family.id] = couple
        return sorted(found.values(), key=lambda couple: (-couple.score, couple.family.id))

    def _can_be(self, family: gm.Family, when: Span, event: str) -> bool | None:
        """Can this couple have had a child, a wedding or a burial then? None when the tree has no date for them."""
        tests: list[bool] = []
        for pid, role in self.tree.parents_in(family):
            if born := self.facts.born(pid):
                oldest = {"birth": tr.OLDEST_CERTAIN[role] + 3, "wedding": 80, "burial": tr.LONGEST_LIFE}[event]
                tests.append(when.high >= born.low + _years(tr.YOUNGEST_MARRIAGE) and when.low <= born.high + _years(oldest))
            if (died := self.facts.died(pid)) and event != "burial":
                tests.append(when.low <= died.high + LATE_BAPTISM + (tr.POSTHUMOUS_DAYS if role == "father" and event == "birth" else 0))
        if wed := family.date("MARR"):
            before, after = {"birth": (10, tr.LONGEST_BIRTH_SPAN + 5), "wedding": (60, 60), "burial": (0, 80)}[event]
            tests.append(when.high >= wed.low - _years(before) and when.low <= wed.high + _years(after))
        if births := [day for child in self.tree.natural_children(family) if (day := self.facts.born(child))]:
            before, after = {"birth": (30, 30), "wedding": (30, 10), "burial": (1, 80)}[event]
            earliest, latest = min(day.high for day in births), max(day.low for day in births)
            tests.append(when.high >= (earliest if event == "wedding" else latest) - _years(before) and when.low <= earliest + _years(after))
        return all(tests) if tests else None

    def _children(self, family: gm.Family, act: ai.Act, role: str, born: Span) -> list[str]:
        """The children with this first name, the best first. A brother of the same name with other dates does not count."""
        found = []
        for child in self.tree.natural_children(family):
            window = self.facts.born(child)
            wed = [day for home in self.facts.marriages[child] if (day := home.date("MARR"))]
            if child not in self.named(act.keys[role]) or window and (window.low > born.high + NEAR or window.high < born.low - NEAR):
                continue
            if act.kind != "burial" or all(day.low <= act.date.high for day in wed):
                found.append((window is None, abs(window.high - act.date.low) if window and act.kind == "baptism" else 0, child))
        return [child for *_, child in sorted(found)]

    def _alive(self, act: ai.Act, pid: str) -> bool:
        """The tree has a date for this person, and none that speaks against the time of the act."""
        born, died = self.facts.born(pid), self.facts.died(pid)
        weddings = [day for family in self.facts.marriages[pid] if (day := family.date("MARR"))]
        tests = [act.date.high >= born.low and act.date.low <= born.high + _years(tr.LONGEST_LIFE)] if born else []
        tests += [act.date.low <= died.high + NEAR] if died else []
        tests += [act.date.high >= day.low - _years(60) and act.date.low <= day.high + _years(80) for day in weddings]
        return bool(tests) and all(tests)

    def _people(self, act: ai.Act, role: str) -> list[str]:
        """People of the tree with the first name and a surname of this person."""
        return sorted(self.named(act.keys[role]) & set().union(*map(self.surname.who, act.surnames(role))))

    # ---- one act ----

    def hint(self, act: ai.Act) -> Hint:
        """The best explanation of an act. `nobody` when no couple and no child with parents of the tree fits."""
        strong = {"wedding": (self._wedding, self._married_again, self._child_of_known_parents), "burial": (self._widowed, self._child)}.get(act.kind, (self._child,))
        weak = {"wedding": (), "burial": (self._one_parent, self._one_name)}.get(act.kind, (self._one_parent,))
        found = [hint for way in strong if (hint := way(act))] or [hint for way in weak if (hint := way(act))]
        if not found:
            return self._nobody(act)
        good = [hint for hint in found if hint.score >= ENOUGH]  # the couple itself goes before the parents of one of them
        return good[0] if good else min(found, key=lambda hint: _ORDER.index(hint.level))

    def _judge(self, act: ai.Act, couples: list[Couple], least: int = 1) -> tuple[Couple | None, str, str]:
        """(the best couple, level, a sentence about others that fit as well)."""
        if not couples or couples[0].score < least:
            return None, "", ""
        best, *others = couples
        rivals = [self._show(couple) for couple in others if couple.score == best.score]
        more = f" and {len(rivals) - FEW} more" if len(rivals) > FEW else ""
        told = f" These fit as well: {'; '.join(rivals[:FEW])}{more}." if rivals else ""
        return best, PROBABLE if best.score >= ENOUGH and best.dated and not rivals and not act.unclear(best.ids) else POSSIBLE, told

    def _show(self, couple: Couple) -> str:
        return f"{self.facts.show(*couple.ids.values())} ({couple.family.id})"

    @staticmethod
    def _hint(level: str, couple: Couple, news: str, text: str, *people: str) -> Hint:
        """An act without news stands in the tree already."""
        return Hint(level if news else KNOWN, " ".join(text.split()), couple.score, list(dict.fromkeys((*couple.ids.values(), *people))))

    def _wedding(self, act: ai.Act) -> Hint | None:
        """The couple stands in the tree. What does the act add?"""
        couples = self.couples(act, ("person", "partner"), Span(act.date.low, act.date.high), "wedding")
        for couple in couples:
            told = couple.family.date("MARR")
            if told and told.exact and act.date.exact and not _near(told, act.date):
                couple.score -= ENOUGH  # two couples of the same names are more likely than two weddings of one couple
        best, level, others = self._judge(act, sorted(couples, key=lambda couple: -couple.score))
        if not best:
            return None
        news = [self._date_news("wedding", best.family.date("MARR"), act, *best.ids.values())]
        news += [self._parent_news(act, role, pid) for role, pid in best.ids.items()]
        told = " ".join(filter(None, news))
        return self._hint(level, best, told, f"The wedding of {self._show(best)}. {told}{others}")

    def _married_again(self, act: ai.Act) -> Hint | None:
        """The remark names the dead husband or wife of one of the two, and that couple stands in the tree."""
        for role in (role for role in ai.PARENTS if role in act.keys and act.widowed):
            for dead in act.mentioned:
                father, mother = (act.names[parent] for parent in ai.PARENTS[role])
                first = replace(act, names=dict.fromkeys(ai.NAMES, "") | {"person": act.names[role], "partner": dead, "father": father, "mother": mother})
                couples = self.couples(first, ("person", "partner"), Span(act.date.low, act.date.high), "burial")
                best, level, others = self._judge(first, [couple for couple in couples if self._outlived(couple, act)])
                if best:
                    pid = best.ids["person"]
                    later = [other for family in self.facts.marriages[pid] if family is not best.family for other in family.spouses if other != pid]
                    told = f"The tree has {f'another marriage of this person, with {self.facts.show(*later)}' if later else 'no other marriage of this person'}. {self._parent_news(first, 'person', pid)}"
                    return self._hint(level, best, "new", f"A later wedding: the remark says \"{act.remark}\", and the tree has the couple {self._show(best)}. {told}{others}")
        return None

    def _outlived(self, couple: Couple, act: ai.Act) -> bool:
        """As far as the tree knows, one of the two was dead at the time of the act and the other was not."""
        alive, dead = (self.facts.died(couple.ids[role]) for role in ("person", "partner"))
        return not (dead and dead.low > act.date.high or alive and alive.high < act.date.low)

    def _child_of_known_parents(self, act: ai.Act) -> Hint | None:
        """The couple is new, but the parents of the husband or of the wife stand in the tree."""
        parts, levels, first, born = [], [], None, _parents_time(act)
        for role, who in (("person", "husband"), ("partner", "wife")):
            couple, level, others = self._judge(act, self.couples(act, ai.PARENTS[role], born, "birth"), least=2)
            if not couple or role not in act.keys:
                continue
            first = first or couple
            levels.append(level)
            children = self._children(couple.family, act, role, born)
            married = [other for child in children for family in self.facts.marriages[child] for other in family.spouses if other != child]
            told = f"{' or '.join(map(self.facts.show, children))}, child of" if children else "a child, not in the tree yet, of"
            now = f" The tree has {f'another marriage, with {self.facts.show(*married)}' if married else 'no marriage of this child'}." if children else ""
            parts.append(f"The {who} is {told} {self._show(couple)}.{now}{others}")
        return self._hint(min(levels, key=_ORDER.index), first, "new", " ".join(parts)) if first else None

    def _child(self, act: ai.Act) -> Hint | None:
        """A child with both parents: a baptism, a confirmation, or the burial of somebody whose parents are named."""
        born = _born(act)
        best, level, others = self._judge(act, self.couples(act, ("father", "mother"), born, "birth"))
        if not best:
            return None
        if "person" not in act.keys:
            return self._hint(POSSIBLE, best, "new", f"A child of {self._show(best)}. The list has no name of the child that can be compared.{others}")
        children = self._children(best.family, act, "person", born)
        if len(children) > 1 and act.kind != "baptism":
            return self._hint(POSSIBLE, best, "which", f"One of these children of {self._show(best)}: {self._cards(children)}. Which of them is it?{others}", *children)
        if children:
            news = self._life_news(act, children[0])
            return self._hint(level, best, news, f"{self.facts.show(children[0])}, child of {self._show(best)}. {news}{others}", children[0])
        same = [child for child in self.tree.natural_children(best.family) if child in self.named(act.keys["person"])]
        other = f" They have another child of this name: {self._cards(same)}." if same else ""
        return self._hint(level, best, "new", f"A child, not in the tree yet, of {self._show(best)}.{other}{others}")

    def _one_parent(self, act: ai.Act) -> Hint | None:
        """Only one of the parents agrees, or is known. Then the child must stand in the tree with that parent."""
        named = _parents_in(act, "person")
        for role in named.values() if "person" in act.keys else ():
            for pid in self._people(act, role):
                for family in self.facts.marriages[pid]:
                    if self._can_be(family, _born(act), "birth") is False:
                        continue
                    children = self._children(family, act, "person", _born(act))
                    if len(named) > 1 and any(other != pid and other not in self.unnamed for other in family.spouses):
                        children = [child for child in children if self._same_birth(act, child)]  # the other parent has another name
                    if children:
                        news = " ".join(filter(None, (self._life_news(act, children[0]), self._parent_news(act, "person", children[0]))))
                        return self._hint(POSSIBLE, Couple(family, {role: pid}, 1), news, f"{self.facts.show(children[0])}, child of {self.facts.show(pid)}. {news}", children[0])
        return None

    def _same_birth(self, act: ai.Act, pid: str) -> bool:
        born = self.facts.born(pid)
        return bool(born and act.date.exact and act.kind == "baptism" and abs(act.date.low - born.high) <= LATE_BAPTISM)

    def _widowed(self, act: ai.Act) -> Hint | None:
        """The burial of a husband or a wife."""
        best, level, others = self._judge(act, self.couples(act, ("person", "partner"), Span(act.date.low, act.date.high), "burial"))
        if not best:
            return None
        dead, told = best.ids["person"], self.facts.died(best.ids["person"])
        news = " ".join(filter(None, (self._life_news(act, dead), self._parent_news(act, "person", dead))))
        if told and act.date.known and (act.date.low - told.high > NEAR or told.low - act.date.high > NEAR):
            level, news = POSSIBLE, f"{news} This may be another couple with the same names."
        who = {"father": "husband", "mother": "wife"}[dict(self.tree.parents_in(best.family))[dead]]
        return self._hint(level, best, news, f"{self.facts.show(dead)}, {who} of {self.facts.show(best.ids['partner'])} ({best.family.id}). {news}{others}")

    def _one_name(self, act: ai.Act) -> Hint | None:
        """A burial that names nobody else. The name and the years must do, so it is a hint only when few people fit."""
        if list(act.keys) != ["person"]:
            return None
        fitting = [pid for pid in self._people(act, "person") if self._alive(act, pid) and (not (died := self.facts.died(pid)) or died.low - act.date.high <= NEAR)]
        if not 0 < len(fitting) <= FEW:
            return None
        news = self._life_news(act, fitting[0]) if len(fitting) == 1 else "Which of them is it?"
        return Hint(POSSIBLE if news else KNOWN, f"Only the name and the years fit: {self.facts.show(*fitting)}. {news}", 0, fitting)

    def _nobody(self, act: ai.Act) -> Hint:
        """No couple fits. A single name may still be somebody of the tree, for example in a second marriage."""
        fitting = sorted({pid for role in act.keys for pid in self._people(act, role) if self._alive(act, pid)})
        text = f"Only one name of the act fits: {self.facts.show(*fitting)}." if 0 < len(fitting) <= FEW else ""
        return Hint(NOBODY, text, int(bool(text)), fitting if text else [])

    # ---- what the act adds ----

    def _cards(self, ids: list[str]) -> str:
        dates = {pid: self.facts.when(pid, day.text) for pid in ids if (day := self.facts.born(pid))}
        return "; ".join(f"{self.facts.show(pid)}, {dates.get(pid, 'no birth date')}" for pid in ids)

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
        return f"The tree has {told.raw} for the {what}.{' One of the two dates may be misread.' if _near(told, act.date) else ''}"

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

    def _parent_news(self, act: ai.Act, role: str, pid: str) -> str:
        """What the act says about the parents of a person when the tree has none, only one, or other ones."""
        named, held, who = _parents_in(act, role), self._parents_of(pid), self.facts.show(pid)
        if not named:
            return ""
        if not held:
            such = [couple for couple in self.couples(act, ai.PARENTS[role], _parents_time(act), "birth") if couple.score > 1][:1]
            known = f" The tree has such a couple: {self._show(such[0])}." if such else ""
            return f"The tree has no parents of {who}. The act names {act.parents_of(role)}.{known}"
        if missing := [part for part in named if part not in held]:
            return f"The tree has no {missing[0]} of {who}. The act names {act.names[named[missing[0]]]}."
        if self._parents(act, role, pid) < 0:
            return f"The tree has other parents of {who}: {self.facts.show(*held.values())}. The act names {act.parents_of(role)}. Is it another couple with these names?"
        return ""


def _rare_places(text: str) -> dict[str, set[str]]:
    """The words of all places in a record. A word of more than every fifth record, such as the country, says nothing."""
    found: dict[str, set[str]] = defaultdict(set)
    owner = ""
    for line in text.splitlines():
        if line.startswith("0 "):
            owner = line.split(" ", 2)[1]
        elif place := _PLACE_LINE.match(line):
            found[owner] |= _place_words(place[1])
    often = Counter(word for words in found.values() for word in words)
    return {owner: {word for word in words if len(found) < 20 or often[word] * 5 <= len(found)} for owner, words in found.items()}


def _parents_in(act: ai.Act, role: str) -> dict[str, str]:
    """"father" and "mother" of a person, with the column of the act that names them."""
    return {part: name for name in ai.PARENTS.get(role, ()) if name in act.keys for part in ("father", "mother") if name.endswith(part)}


def _born(act: ai.Act) -> Span:
    """When the person of a baptism, a burial or another act can have been born."""
    return Span(act.date.low - {"burial": _years(90), "baptism": LATE_BAPTISM}.get(act.kind, _years(30)), act.date.high)


def _parents_time(act: ai.Act) -> Span:
    """When the parents named in an act had this child: long before its wedding."""
    return Span(act.date.low - _years(70), act.date.high - _years(tr.YOUNGEST_MARRIAGE)) if act.kind == "wedding" else _born(act)


# --------------------------------------------------------------------------------------
# All lists, and the list of empty searches
# --------------------------------------------------------------------------------------

@dataclass
class Match:
    acts: ai.ActList
    act: ai.Act
    hint: Hint


def match(tree: Matcher, lists: Iterable[ai.ActList]) -> list[Match]:
    """A hint for each act, the best first. Acts of the last 110 years are not compared, because living people stand in them."""
    found = [Match(acts, act, Hint(HIDDEN) if acts.recent(act) else tree.hint(act)) for acts in lists for act in acts.acts]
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
