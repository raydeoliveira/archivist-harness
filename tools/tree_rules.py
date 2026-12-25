#!/usr/bin/env python3
"""The tests behind `archivist tree-check`. Each one found real errors in a real family tree.

Every test is a generator that takes a `Facts` view of the tree and yields `Finding`s. The table
`TESTS` at the end gives the name, the reason and the way to settle each test.

Levels:
- error:  the facts cannot all be true, or are very unlikely. Something in the file is probably wrong.
- review: two records or two facts need a comparison by eye.
- advice: often right. Worth a look when you work on this family anyway.
A date with ABT, EST, CAL or INT, or on hold (`2 _DISPUTED_DATE`), never gives more than `review`.
Within a level the score follows `MEASURED`: how often such a finding led to a correction in a real tree.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from functools import cached_property
from itertools import combinations
from pathlib import Path
import re
import sys
from typing import Callable, Iterable, Iterator

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import named_relatives as nr  # noqa: E402

YOUNGEST = {"mother": 16, "father": 16}
YOUNGEST_CERTAIN = {"mother": 13, "father": 14}
OLDEST = {"mother": 50, "father": 70}
OLDEST_CERTAIN = {"mother": 52, "father": 80}
POSTHUMOUS_DAYS = 300
FULL_TERM_DAYS = 270
SHORTEST_BIRTH_GAP_DAYS = 210
LONGEST_BIRTH_SPAN = 27
LONGEST_BIRTH_SPAN_CERTAIN = 30
LATEST_BIRTH_AFTER_WEDDING = 30
YOUNGEST_MARRIAGE = 12
LATE_BAPTISM_DAYS = 60
GROWN_UP = 12
LONGEST_LIFE = 105
LIVING_YEARS = 110

# Events that need a living person. Probate, wills and later ordinances may follow the burial.
_LIFE_EVENTS = {
    "BIRT": "birth", "BAPM": "baptism", "CHR": "baptism", "RESI": "residence", "CENS": "census", "OCCU": "occupation",
    "EDUC": "school", "GRAD": "graduation", "IMMI": "immigration", "EMIG": "emigration", "NATU": "naturalisation",
    "CONF": "confirmation", "FCOM": "first communion", "ORDN": "ordination", "RETI": "retirement",
}
_TWIN_WORDS = re.compile(r"\b(?:twins?|triplets?|g[eéê]me[oa]s?|geminad[oa]s?|mellizos?|jumeaux|jumelles)\b", re.IGNORECASE)


@dataclass(slots=True)
class Finding:
    """One probable error. `basis` holds the values it rests on, so a changed value makes a new finding."""

    test: str
    level: str
    score: int
    people: list[str]
    families: list[str]
    message: str
    basis: list[str] = field(default_factory=list)

    @property
    def records(self) -> list[str]:
        return self.people + self.families


@dataclass(frozen=True, slots=True)
class Window:
    """The first and last day an event can have happened, and whether each end is certain."""

    low: int
    high: int
    low_sure: bool
    high_sure: bool
    text: str  # "born 5 JUN 1700", for `basis`; `Facts.when` gives the form for a message
    held: bool = False


def _window(value: gm.DateValue, label: str, *, back: int = 0, held: bool = False) -> Window:
    """`back` widens the start for a stand-in date: a birth lies some time before the baptism."""
    sure = not value.approx and not held
    low = value.low - back if value.low > gm.OPEN_LOW else value.low
    return Window(low, value.high, sure and not back, sure, f"{label} {value.raw}{', a date on hold' if held else ''}", held)


def _begin_or_end(person: gm.Person, own: tuple, label: str, stand_in: tuple, other_label: str, back: int) -> Window | None:
    if value := person.date(*own):
        return _window(value, label)
    if value := person.date(*stand_in):
        return _window(value, other_label, back=back)
    held = person.held(*own)
    return _window(held, label, held=True) if held else None


def _years(days: int) -> float:
    return days / gm.YEAR


def _level(sure: bool) -> str:
    return "error" if sure else "review"


class _Lists(dict):
    """Lists by ID. An ID without an entry gives an empty list and stays without an entry, so a loop over it is safe."""

    def __missing__(self, key: str) -> list:
        return []

    def add(self, key: str, item: object) -> None:
        self.setdefault(key, []).append(item)


class Facts:
    """A tree plus the small indexes that several tests share."""

    def __init__(self, tree: gm.Tree, today: int) -> None:
        self.tree = tree
        self.today = today
        self.marriages: dict[str, list[gm.Family]] = _Lists()
        self.homes: dict[str, list[gm.Family]] = _Lists()
        for family in tree.families.values():
            for pid in dict.fromkeys(family.spouses):
                if pid in tree.people:
                    self.marriages.add(pid, family)
            for cid in tree.natural_children(family):
                self.homes.add(cid, family)
        self._born: dict[str, Window | None] = {}
        self._died: dict[str, Window | None] = {}

    @cached_property
    def living(self) -> dict[str, str]:
        return possibly_living(self)

    def born(self, pid: str) -> Window | None:
        """Birth, or else the baptism as its latest day, or else a birth date on hold."""
        if pid not in self._born:
            self._born[pid] = _begin_or_end(self.tree.people[pid], ("BIRT",), "born", ("BAPM", "CHR"), "baptised", 366)
        return self._born[pid]

    def died(self, pid: str) -> Window | None:
        """Death, or else the burial as its latest day, or else a death date on hold."""
        if pid not in self._died:
            self._died[pid] = _begin_or_end(self.tree.people[pid], ("DEAT",), "died", ("BURI", "CREM"), "buried", 31)
        return self._died[pid]

    def when(self, pid: str, text: str) -> str:
        """A date for a message. Dates of people who may be living stay out of every report."""
        return "date hidden" if pid in self.living else text

    def wedding(self, family: gm.Family) -> str:
        """The wedding date for a message, hidden when one of the couple may be living."""
        value = family.date("MARR")
        return "no wedding date" if not value else "date hidden" if any(p in self.living for p in family.spouses) else value.raw

    def show(self, *ids: str) -> str:
        """IDs with names. A person who may be living is shown by ID only, because reports get shared."""
        parts = []
        for pid in ids:
            person = self.tree.people.get(pid)
            name = "" if person is None else " (possibly living)" if pid in self.living else f" {person.name}"
            parts.append(pid + name)
        return ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1] if parts else ""

    def parent_pairs(self) -> Iterator[tuple[gm.Family, str, str, list[str]]]:
        """(family, parent, 'mother' or 'father', children) for every parent with children by birth."""
        for family in self.tree.families.values():
            children = self.tree.natural_children(family)
            if children:
                for pid, role in self.tree.parents_in(family):
                    yield family, pid, role, [c for c in children if c != pid]


# --------------------------------------------------------------------------------------
# One person: impossible dates, order of events, length of life, names
# --------------------------------------------------------------------------------------

def impossible_date(facts: Facts) -> Iterator[Finding]:
    owners = [(p.id, p.events, [p.id], []) for p in facts.tree.people.values()]
    owners += [(f.id, f.events, [s for s in f.spouses if s in facts.tree.people], [f.id]) for f in facts.tree.families.values()]
    for owner, events, people, families in owners:
        for event in events:
            if event.date and event.date.problem == "no-such-day":
                leap = re.match(r"29 FEB", event.date.raw.strip(), re.IGNORECASE)
                hint = " (29 February 1700, 1800 and 1900 exist only in the old Julian calendar)" if leap else ""
                shown = "hidden" if any(p in facts.living for p in people) else event.date.raw
                yield Finding(
                    "impossible-date", "review" if leap else "error", 80, people, families,
                    f"{facts.show(*people) or owner} has a {event.tag} date that no calendar has: {shown}{hint}.",
                    [event.tag, event.date.raw],
                )


def _dated(person: gm.Person, *tags: str) -> Iterator[gm.DateValue]:
    return (e.date for e in person.events if e.tag in tags and e.date and e.date.known)


def birth_baptism(facts: Facts) -> Iterator[Finding]:
    """Same day and month in another year, or the same date twice."""
    for person in facts.tree.people.values():
        birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
        if not (birth and baptism and birth.ymd and baptism.ymd) or birth.ymd[1:] != baptism.ymd[1:]:
            continue
        gap = abs(baptism.ymd[0] - birth.ymd[0])
        dates = [birth.raw, baptism.raw]
        born, baptised = (facts.when(person.id, d) for d in dates)
        if gap:
            yield Finding(
                "birth-baptism-year", "error", 88, [person.id], [],
                f"{facts.show(person.id)}: birth ({born}) and baptism ({baptised}) have the same day and month, "
                f"{gap} year{'s' if gap != 1 else ''} apart. One year is probably a slip.", dates,
            )
        else:
            yield Finding(
                "birth-is-baptism", "advice", 20, [person.id], [],
                f"{facts.show(person.id)}: birth and baptism have the same date ({born}).", dates,
            )


def late_baptism(facts: Facts) -> Iterator[Finding]:
    """Before 1850 a child was baptised within days or a few weeks."""
    for person in facts.tree.people.values():
        birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
        if not (birth and baptism and birth.ymd and baptism.ymd) or birth.ymd[0] >= 1850 or _same_anniversary(birth, baptism):
            continue
        days = baptism.low - birth.high
        if days > LATE_BAPTISM_DAYS:
            yield Finding(
                "late-baptism", "review", 52, [person.id], [],
                f"{facts.show(person.id)} was baptised {days} days after the birth: {birth.raw} and {baptism.raw}.", [birth.raw, baptism.raw],
            )


def died_as_child(facts: Facts) -> Iterator[Finding]:
    """A person who died before the age of twelve has no wife, husband or children."""
    for pid, families in facts.marriages.items():
        born, died = facts.born(pid), facts.died(pid)
        if born and died and 0 <= _years(died.high - born.low) < GROWN_UP:
            yield Finding(
                "died-as-child", _level(born.low_sure and died.high_sure), 86, [pid], [f.id for f in families],
                f"{facts.show(pid)} died before the age of {GROWN_UP} ({facts.when(pid, f'{born.text}, {died.text}')}), "
                f"but stands as a husband, wife or parent.", [born.text, died.text],
            )


def _before(a: gm.DateValue, b: gm.DateValue) -> bool:
    return a.high < b.low


def _same_anniversary(a: gm.DateValue, b: gm.DateValue) -> bool:
    return bool(a.ymd and b.ymd and a.ymd[1:] == b.ymd[1:])


@dataclass(frozen=True, slots=True)
class _Clash:
    what: str
    value: gm.DateValue
    how: str
    other: gm.DateValue
    sure: bool = True


def event_order(facts: Facts) -> Iterator[Finding]:
    """Baptism before birth, burial before death, or life events outside the life."""
    for person in facts.tree.people.values():
        clashes = list(_order_clashes(facts, person))
        if clashes:
            sure = any(c.sure and not c.value.approx and not c.other.approx for c in clashes)
            text = "; ".join(
                f"{c.what} ({facts.when(person.id, c.value.raw)}) stands {c.how} ({facts.when(person.id, c.other.raw)})" for c in clashes
            )
            yield Finding(
                "event-order", _level(sure), 90, [person.id], [], f"{facts.show(person.id)}: {text}.",
                [f"{c.what} {c.value.raw}" for c in clashes],
            )


def _order_clashes(facts: Facts, person: gm.Person) -> Iterator[_Clash]:
    birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
    death, burial = person.date("DEAT"), person.date("BURI", "CREM")
    if birth and baptism and _before(baptism, birth) and not _same_anniversary(birth, baptism):
        yield _Clash("baptism", baptism, "before the birth", birth)
    if death and burial and _before(burial, death):
        yield _Clash("burial", burial, "before the death", death)
    elif death and burial and death.ymd and burial.ymd and burial.low - death.high > 60:
        yield _Clash("burial", burial, f"{burial.low - death.high} days after the death", death, sure=False)
    start = ("birth", birth) if birth else ("baptism", baptism)
    end = ("death", death) if death else ("burial", burial)
    if start[1] and end[1] and _before(end[1], start[1]):
        yield _Clash(end[0], end[1], f"before the {start[0]}", start[1])
    else:
        yield from _outside_life(facts, person, start, end)


def _life_events(facts: Facts, person: gm.Person) -> list[tuple[str, gm.DateValue]]:
    """Dated events that need a living person, with the weddings."""
    events = [(_LIFE_EVENTS[e.tag], e.date) for e in person.events if e.tag in _LIFE_EVENTS and e.date and e.date.known]
    events += [("marriage", value) for f in facts.marriages[person.id] if (value := f.date("MARR"))]
    return list(dict.fromkeys(events))


def _outside_life(facts: Facts, person: gm.Person, start: tuple, end: tuple) -> Iterator[_Clash]:
    for what, value in _life_events(facts, person):
        if end[1] and _before(end[1], value):
            yield _Clash(what, value, f"after the {end[0]}", end[1])
        elif start[1] and what not in ("birth", "baptism") and _before(value, start[1]):
            yield _Clash(what, value, f"before the {start[0]}", start[1])


def lifespan(facts: Facts) -> Iterator[Finding]:
    """The last sign of life is the death, or else the latest event that needs a living person."""
    for pid, person in facts.tree.people.items():
        born, last = facts.born(pid), facts.died(pid)
        if born and not last:
            what, value = max(_life_events(facts, person), key=lambda event: event[1].low, default=("", None))
            last = _window(value, what) if value else None
        if born and last and _years(last.low - born.high) > LONGEST_LIFE:
            age = int(_years(last.low - born.high))
            if age > 1000:
                continue  # one end is open
            yield Finding(
                "lifespan", _level(last.low_sure and born.high_sure), min(95, 60 + age - LONGEST_LIFE), [pid], [],
                f"{facts.show(pid)} would have lived at least {age} years: {facts.when(pid, f'{born.text}, {last.text}')}.", [born.text, last.text],
            )


def odd_name(facts: Facts) -> Iterator[Finding]:
    """Empty names, placeholders in the place of a parent, digits, and the same word twice in a row."""
    for person in facts.tree.people.values():
        written = person.name
        words = [w for w in re.findall(r"[^\W\d_]{2,}", gm.strip_accents(written).lower())]
        doubled = next((a for a, b in zip(words, words[1:]) if a == b and a not in gm.PARTICLES), "")
        key = person.key
        if key.nobody and facts.marriages[person.id]:
            yield Finding(
                "odd-name", "review", 25, [person.id], [f.id for f in facts.marriages[person.id]],
                f"{person.id} \"{written}\" is not a person, but stands as a parent or spouse. Leave an unknown place empty.", [written],
            )
        elif not key.words or key.nobody or key.first in gm.UNKNOWN_WORDS and not key.rest:
            yield Finding("odd-name", "advice", 10, [person.id], [], f"{person.id} has no real name: \"{written}\".", [written])
        elif doubled:
            yield Finding(
                "odd-name", "review", 20, [person.id], [],
                f"{facts.show(person.id)}: the name holds the word \"{doubled}\" twice in a row.", [written],
            )
        elif blank := next((w for w in key.rest if len(w) > 1 and w in gm.UNKNOWN_NAME_WORDS), ""):
            yield Finding(
                "odd-name", "review", 19, [person.id], [],
                f"{facts.show(person.id)}: the word \"{blank}\" in the name only says that a part is unknown. Leave that part empty.", [written],
            )
        elif re.search(r"\d", written):
            yield Finding("odd-name", "review", 18, [person.id], [], f"{facts.show(person.id)}: the name holds a number.", [written])


# --------------------------------------------------------------------------------------
# Parents and children
# --------------------------------------------------------------------------------------

def _share(children: list[str], total: int) -> str:
    return f"{len(children)} of {total} children" if total > 1 else "the only child"


def parent_age(facts: Facts) -> Iterator[Finding]:
    """One finding for each parent and family, so that one wrong birth year is not reported nine times."""
    for family, pid, role, children in facts.parent_pairs():
        parent = facts.born(pid)
        if not parent:
            continue
        found = []
        for cid in children:
            child = facts.born(cid)
            if not child:
                continue
            most, least = _years(child.high - parent.low), _years(child.low - parent.high)
            if most < YOUNGEST[role] and most > -1000:
                sure = child.high_sure and parent.low_sure and most < YOUNGEST_CERTAIN[role]
                found.append((cid, child, f"at most {max(0, int(most))}" if most >= 0 else "not yet born", sure, YOUNGEST[role] - most))
            elif OLDEST[role] < least < 1000:
                sure = child.low_sure and parent.high_sure and least > OLDEST_CERTAIN[role]
                found.append((cid, child, f"at least {int(least)}", sure, least - OLDEST[role]))
        if found:
            dated = [c for c in children if facts.born(c)]
            details = "; ".join(f"{facts.show(cid)} ({facts.when(cid, child.text)}): {role} {age}" for cid, child, age, _, _ in found)
            certain = any(f[3] for f in found)
            yield Finding(
                "parent-age", _level(certain), 75 + min(20, int(max(f[4] for f in found))) if certain else 78,
                [pid, *(f[0] for f in found)], [family.id],
                f"Age of the {role} {facts.show(pid)} ({facts.when(pid, parent.text)}) does not fit "
                f"{_share([f[0] for f in found], len(dated))}: {details}.",
                [parent.text, *(f[1].text for f in found)],
            )


def born_after_parent_death(facts: Facts) -> Iterator[Finding]:
    for family, pid, role, children in facts.parent_pairs():
        end = facts.died(pid)
        if not end:
            continue
        allowed = POSTHUMOUS_DAYS if role == "father" else 0
        late = [(cid, w) for cid in children if (w := facts.born(cid)) and allowed < w.low - end.high < 10 ** 6]
        if late:
            days = min(w.low - end.high for _, w in late)
            sure = end.high_sure and any(w.low_sure for _, w in late)
            dated = [c for c in children if facts.born(c)]
            details = "; ".join(f"{facts.show(cid)} ({facts.when(cid, w.text)})" for cid, w in late)
            yield Finding(
                "born-after-parent-death", _level(sure), 80 + min(15, days // 365), [pid, *(c for c, _ in late)], [family.id],
                f"The {role} {facts.show(pid)} ({facts.when(pid, end.text)}) was dead when {_share([c for c, _ in late], len(dated))} was born: {details}.",
                [end.text, *(w.text for _, w in late)],
            )


def _by_mother(facts: Facts) -> dict[str, list[str]]:
    """Mother -> her children from all marriages."""
    children: dict[str, dict[str, None]] = defaultdict(dict)
    for _, pid, role, kids in facts.parent_pairs():
        if role == "mother":
            children[pid].update(dict.fromkeys(kids))
    return {mother: list(kids) for mother, kids in children.items()}


def births_too_far_apart(facts: Facts) -> Iterator[Finding]:
    """More years between the first and the last child than one mother can have."""
    for mother, kids in _by_mother(facts).items():
        births = [(w, c) for c in kids if (w := facts.born(c)) and gm.OPEN_LOW < w.low and w.high < gm.OPEN_HIGH]
        if len(births) < 2:
            continue
        first, last = min(births, key=lambda b: b[0].high), max(births, key=lambda b: b[0].low)
        span = _years(last[0].low - first[0].high)
        if span > LONGEST_BIRTH_SPAN:
            sure = first[0].high_sure and last[0].low_sure and span > LONGEST_BIRTH_SPAN_CERTAIN
            yield Finding(
                "births-too-far-apart", _level(sure), 87 if sure else 55, [mother, first[1], last[1]],
                list(dict.fromkeys(f.id for c in (first[1], last[1]) for f in facts.homes[c])),
                f"The children of {facts.show(mother)} were born over at least {int(span)} years: {facts.show(first[1])} "
                f"({facts.when(first[1], first[0].text)}) to {facts.show(last[1])} ({facts.when(last[1], last[0].text)}).",
                [first[0].text, last[0].text],
            )


def births_too_close(facts: Facts) -> Iterator[Finding]:
    """Two births to one mother less than nine months apart, except twins."""
    for mother, kids in _by_mother(facts).items():
        dated = []
        for cid in kids:
            person = facts.tree.people[cid]
            birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
            exact = birth if birth and birth.ymd else baptism if not birth and baptism and baptism.ymd else None
            if exact:
                dated.append((exact.low, birth is exact, cid, ("born " if birth is exact else "baptised ") + exact.raw))
        dated.sort()
        for (day_a, sure_a, a, text_a), (day_b, sure_b, b, text_b) in zip(dated, dated[1:]):
            gap = day_b - day_a
            twins = gap <= 2 or (not (sure_a and sure_b) and gap <= 15)
            if twins or gap >= FULL_TERM_DAYS:
                continue
            level = _level(sure_a and sure_b and gap < SHORTEST_BIRTH_GAP_DAYS)
            homes = [f.id for f in facts.homes[a] if f in facts.homes[b]] or [f.id for f in (*facts.homes[a], *facts.homes[b])]
            yield Finding(
                "births-too-close", level, 85 - gap // 6, [a, b, mother], list(dict.fromkeys(homes)),
                f"{facts.show(a)} ({facts.when(a, text_a)}) and {facts.show(b)} ({facts.when(b, text_b)}) are {gap} days apart, "
                f"but have one mother, {facts.show(mother)}.",
                [text_a, text_b],
            )


def born_before_wedding(facts: Facts) -> Iterator[Finding]:
    for family in facts.tree.families.values():
        wedding = family.date("MARR")
        if not wedding or wedding.approx:
            continue
        children = [(c, w) for c in facts.tree.natural_children(family) if (w := facts.born(c))]
        early = [(c, w) for c, w in children if w.high_sure and 366 < wedding.low - w.high < 10 ** 6]
        if early:
            years = int(_years(wedding.low - min(w.high for _, w in early)))
            details = "; ".join(f"{facts.show(c)} ({facts.when(c, w.text)})" for c, w in early)
            parents = [s for s in family.spouses if s in facts.tree.people]
            yield Finding(
                "born-before-wedding", "review" if years >= 3 else "advice", 62 + min(10, years) if years >= 3 else 30, [c for c, _ in early] + parents, [family.id],
                f"Wedding of {facts.show(*parents) or family.id} ({facts.wedding(family)}): {_share([c for c, _ in early], len(children))} came "
                f"up to {years} year{'s' if years != 1 else ''} earlier: {details}.", [wedding.raw, *(w.text for _, w in early)],
            )


def born_long_after_wedding(facts: Facts) -> Iterator[Finding]:
    for family in facts.tree.families.values():
        wedding = family.date("MARR")
        children = [(c, w) for c in facts.tree.natural_children(family) if (w := facts.born(c))] if wedding else []
        late = [(c, w) for c, w in children if LATEST_BIRTH_AFTER_WEDDING < _years(w.low - wedding.high) < 1000]
        if late:
            years = int(_years(max(w.low for _, w in late) - wedding.high))
            parents = [s for s in family.spouses if s in facts.tree.people]
            details = "; ".join(f"{facts.show(c)} ({facts.when(c, w.text)})" for c, w in late)
            yield Finding(
                "born-long-after-wedding", "review", 76, [c for c, _ in late] + parents, [family.id],
                f"Wedding of {facts.show(*parents) or family.id} ({facts.wedding(family)}): {_share([c for c, _ in late], len(children))} came "
                f"up to {years} years later: {details}.", [wedding.raw, *(w.text for _, w in late)],
            )


def other_marriage(facts: Facts) -> Iterator[Finding]:
    """Children who stand with one marriage of a parent, although their birth fits only another one."""
    for pid, families in facts.marriages.items():
        for home in families if len(families) > 1 else ():
            children = [(c, w) for c in facts.tree.natural_children(home) if (w := facts.born(c)) and gm.OPEN_LOW < w.low and w.high < gm.OPEN_HIGH]
            fits: dict[str, list[tuple[str, Window]]] = defaultdict(list)
            for cid, born in children:
                others = [f for f in families if f is not home and _fits_other(facts, pid, born, home, f)]
                if others:  # the last wedding before the birth is the one that counts
                    fits[max(others, key=lambda f: f.date("MARR").low).id].append((cid, born))
            for other, found in fits.items():
                yield _other_marriage_finding(facts, pid, home, facts.tree.families[other], found, len(children))


def _partner(facts: Facts, pid: str, family: gm.Family) -> str:
    return next((s for s in family.spouses if s != pid and s in facts.tree.people), "")


def _fits_other(facts: Facts, pid: str, born: Window, home: gm.Family, other: gm.Family) -> bool:
    """Born after the parent had married the other partner, and not after a later wedding in the own family."""
    own, wedding, partner = home.date("MARR"), other.date("MARR"), _partner(facts, pid, other)
    if not wedding or wedding.approx or not partner or partner in home.spouses or any(e.tag == "DIV" for e in other.events):
        return False
    gone = facts.died(partner)
    if gone and gone.high < born.low:
        return False  # the other marriage was over by then
    if born.low - wedding.high > FULL_TERM_DAYS and not (own and own.high >= wedding.low):
        return True
    return bool(own and not own.approx and born.high < own.low and wedding.high < born.low)


def _other_marriage_finding(facts: Facts, pid: str, home: gm.Family, other: gm.Family, fits: list[tuple[str, Window]], total: int) -> Finding:
    own, wedding, partner = home.date("MARR"), other.date("MARR"), _partner(facts, pid, other)
    level = "advice" if _divorce_possible(min(w.low for _, w in fits)) else "review"
    linked = [s for s in home.spouses if s != pid and s in facts.tree.people]
    details = "; ".join(f"{facts.show(c)} ({facts.when(c, w.text)})" for c, w in fits)
    of_home = f"wedding {facts.wedding(home)}" if own else "no wedding date"
    return Finding(
        "other-marriage", level, 74 if own else 66, [pid, *(c for c, _ in fits), *linked, partner], [home.id, other.id],
        f"{facts.show(pid)} had married {facts.show(partner)} ({other.id}, {facts.wedding(other)}) before {_share([c for c, _ in fits], total)} "
        f"of {home.id} with {facts.show(*linked) or 'nobody'} ({of_home}) was born: {details}. Which marriage do they belong to?",
        [wedding.raw, own.raw if own else "", *(w.text for _, w in fits)],
    )


# --------------------------------------------------------------------------------------
# Couples
# --------------------------------------------------------------------------------------

def marriage_age(facts: Facts) -> Iterator[Finding]:
    for family in facts.tree.families.values():
        wedding = family.date("MARR")
        for pid in dict.fromkeys(family.spouses) if wedding else ():
            born = facts.born(pid) if pid in facts.tree.people else None
            most = _years(wedding.high - born.low) if born else 0
            if born and 0 <= most < YOUNGEST_MARRIAGE + 4:
                sure = born.low_sure and not wedding.approx
                level = "advice" if most >= YOUNGEST_MARRIAGE + 2 else _level(sure and most < YOUNGEST_MARRIAGE)
                yield Finding(
                    "marriage-age", level, {"error": 80, "review": 62, "advice": 30}[level], [pid], [family.id],
                    f"{facts.show(pid)} ({facts.when(pid, born.text)}) was at most {int(most)} at the wedding "
                    f"({facts.wedding(family)}).", [born.text, wedding.raw],
                )


@dataclass(frozen=True, slots=True)
class _Union:
    family: gm.Family
    partner: str
    begin: gm.DateValue
    shown: str


def _unions(facts: Facts, pid: str) -> list[_Union]:
    """The marriages of one person in order, by wedding date or else by the first child."""
    out = []
    for family in facts.marriages[pid]:
        partner = next((s for s in family.spouses if s != pid and s in facts.tree.people), "")
        births = [(d, c) for c in facts.tree.natural_children(family) for d in _dated(facts.tree.people[c], "BIRT", "BAPM", "CHR") if d.ymd]
        begin, shown = family.date("MARR"), f"wedding {facts.wedding(family)}"
        if not begin and births:
            begin, child = min(births, key=lambda b: b[0].low)
            shown = f"first child {facts.when(child, begin.raw)}"
        if partner and begin and begin.high < gm.OPEN_HIGH:
            out.append(_Union(family, partner, begin, shown))
    return sorted(out, key=lambda u: u.begin.high)


def spouse_deaths(facts: Facts) -> Iterator[Finding]:
    """A later marriage while the first spouse lives. Often the two deaths were exchanged."""
    for pid in facts.tree.people:
        unions = _unions(facts, pid) if len(facts.marriages[pid]) > 1 else []
        for i, second in enumerate(unions):
            for first in unions[:i]:
                if first.partner == second.partner or not first.begin.high < second.begin.low:
                    continue
                yield from _remarriage(facts, pid, first, second)


def _divorce_possible(day: int) -> bool:
    """After 1900 a second marriage does not show that the first husband or wife was dead."""
    return day > gm.day_number(1900, 1, 1)


def _remarriage(facts: Facts, pid: str, first: _Union, second: _Union) -> Iterator[Finding]:
    gone = facts.died(first.partner)
    if not gone or gone.low <= second.begin.high or gone.low == gm.OPEN_LOW:
        return
    if any(e.tag == "DIV" for e in first.family.events):
        return
    families = [first.family.id, second.family.id]
    for other in (second.partner, pid):
        end = facts.died(other)
        if end and end.high < second.begin.low and end.high_sure and gone.low_sure:
            yield Finding(
                "exchanged-deaths", "error", 92, [first.partner, other, *([pid] if other != pid else [])], families,
                f"The deaths of {facts.show(first.partner)} ({facts.when(first.partner, gone.text)}) and {facts.show(other)} "
                f"({facts.when(other, end.text)}) look exchanged: "
                f"{facts.show(pid)} was already with {facts.show(second.partner)} by the {second.shown}.",
                [gone.text, end.text, second.begin.raw],
            )
            return
    yield Finding(
        "remarried-too-early", "advice" if _divorce_possible(second.begin.low) else "review", 34, [pid, first.partner, second.partner], families,
        f"{facts.show(pid)} was with {facts.show(second.partner)} by the {second.shown}, but the earlier spouse "
        f"{facts.show(first.partner)} {facts.when(first.partner, gone.text)}.", [gone.text, second.begin.raw],
    )


def wedding_date_copied(facts: Facts) -> Iterator[Finding]:
    """The wedding day of a couple also stands as the wedding of their child, or as a birth, baptism or death in the family."""
    for family in facts.tree.families.values():
        wedding = family.date("MARR")
        if not wedding or not wedding.ymd:
            continue
        parents = [p for p in family.spouses if p in facts.tree.people]
        for what, people, families, sure in _same_day(facts, family, parents, wedding.ymd):
            when = "date hidden" if any(p in facts.living for p in people) else facts.wedding(family)
            yield Finding(
                "wedding-date-copied", _level(sure), 84 if sure else 46, list(dict.fromkeys([*people, *parents])), [family.id, *families],
                f"The wedding of {facts.show(*parents) or family.id} ({when}) has exactly the same date as {what}.", [wedding.raw, what.split(" of ")[0]],
            )


def _same_day(facts: Facts, family: gm.Family, parents: list[str], day: tuple) -> Iterator[tuple[str, list[str], list[str], bool]]:
    """(what, people, families, sure) for every other event of the household on that day."""
    children = facts.tree.natural_children(family)
    for cid in children:
        for own in facts.marriages[cid]:
            if own is not family and (value := own.date("MARR")) and value.ymd == day:
                yield f"the wedding of their child {facts.show(cid)}", [cid], [own.id], True
    for pid in (*parents, *children):
        for what, tags in (("birth", ("BIRT",)), ("baptism", ("BAPM", "CHR")), ("death", ("DEAT",)), ("burial", ("BURI",))):
            value = facts.tree.people[pid].date(*tags)
            if value and value.ymd == day:
                yield f"the {what} of {facts.show(pid)}", [pid], [], pid in parents and what in ("birth", "baptism")


def same_date_relatives(facts: Facts) -> Iterator[Finding]:
    """Relatives with exactly the same date: most often one date typed or copied on both."""
    seen = set()
    for family in facts.tree.families.values():
        parents = [pid for pid, _ in facts.tree.parents_in(family)]
        members = list(dict.fromkeys(parents + facts.tree.natural_children(family)))
        shared: dict[tuple, dict[str, str]] = defaultdict(dict)
        for what, tags in (("birth", ("BIRT",)), ("baptism", ("BAPM", "CHR")), ("death", ("DEAT",))):
            groups: dict[tuple, list[str]] = defaultdict(list)
            for pid in members:
                value = facts.tree.people[pid].date(*tags)
                if value and value.ymd:
                    groups[value.ymd].append(pid)
            for people in groups.values():
                people = _without_copies(facts, people)
                if len(people) > 1:
                    shared[tuple(people)][what] = facts.tree.people[people[0]].date(*tags).raw
        for people, dates in shared.items():
            if (frozenset(people), *dates) not in seen:
                seen.add((frozenset(people), *dates))
                yield from _same_dates(facts, family, list(people), dates, parents)


def _same_dates(facts: Facts, family: gm.Family, people: list[str], dates: dict[str, str], parents: list[str]) -> Iterator[Finding]:
    """Twins explain equal births and baptisms; one illness explains equal deaths of small children."""
    older, younger = [p for p in people if p in parents], [p for p in people if p not in parents]
    who = "The couple" if not younger else "Brothers or sisters" if not older else "Parent and child"
    level, score, note = "review", 30, " It can be true, or one date was copied."
    if not older and "death" not in dates:
        if any(_TWIN_WORDS.search(t) for p in people for t in facts.tree.people[p].texts):
            return
        score, note = 45 if len(dates) == 1 else 28, " Twins, or one date copied."
    elif younger and _died_as_infants(facts, younger) and (not older or list(dates) == ["death"]):
        score, note = 25, " They died as small children, so one illness or birth may explain it."
    elif older and younger or len(dates) > 1:
        level, score, note = "error", 82, ""
    hidden = any(p in facts.living for p in people)
    shown = " and ".join(f"{what} date ({'date hidden' if hidden else raw})" for what, raw in dates.items())
    yield Finding(
        "same-date-relatives", level, score, people, [family.id],
        f"{who} {facts.show(*people)} have exactly the same {shown}.{note}", [f"{what} {raw}" for what, raw in dates.items()],
    )


def _without_copies(facts: Facts, people: list[str]) -> list[str]:
    """One child entered twice is a matter for `duplicate-person`, not a copied date."""
    kept: list[str] = []
    for pid in people:
        first = facts.tree.people[pid].key.first
        if not any(facts.tree.people[k].key.first == first and may_be_one(facts, k, pid) for k in kept):
            kept.append(pid)
    return kept


def _died_as_infants(facts: Facts, people: list[str]) -> bool:
    """At least one died before the age of five, and the others did too or left no age and no marriage."""
    young, open_age = 0, 0
    for pid in people:
        born, died = facts.born(pid), facts.died(pid)
        if born and died and died.high - born.low < 5 * gm.YEAR:
            young += 1
        elif not born and not facts.marriages[pid]:
            open_age += 1
    return young > 0 and young + open_age == len(people)


# --------------------------------------------------------------------------------------
# Duplicates
# --------------------------------------------------------------------------------------

def _clash(a: Window | None, b: Window | None, years: int) -> bool:
    """True when two dates are certainly more than so many years apart. A date on hold decides nothing."""
    gap = int(years * gm.YEAR) + 1
    return bool(a and b and not a.held and not b.held and (a.low - b.high > gap or b.low - a.high > gap))


def may_be_one(facts: Facts, a: str, b: str, *, years: int = 2) -> bool:
    """False when sex, by-names or dates show two different people. `years` is how far the dates may lie apart."""
    pa, pb = facts.tree.people[a], facts.tree.people[b]
    if {pa.sex, pb.sex} == {"M", "F"} or pa.key.marks != pb.key.marks and pa.key.marks and pb.key.marks:
        return False
    return not _clash(facts.born(a), facts.born(b), years) and not _clash(facts.died(a), facts.died(b), years)


def outlived(facts: Facts, a: str, b: str) -> bool:
    """True when one of the two had died before a day on which the other lived. The name of a dead child was often given again."""
    for first, other in ((a, b), (b, a)):
        end = facts.died(first)
        alive = [*_dated(facts.tree.people[other], *_LIFE_EVENTS), *(d for f in facts.marriages[other] if (d := f.date("MARR")))]
        if end and end.high_sure and any(not d.approx and end.high < d.low < gm.OPEN_HIGH for d in alive):
            return True
    return False


def _years_active(facts: Facts, family: gm.Family) -> tuple[int, int] | None:
    dates = [family.date("MARR")] + [facts.tree.people[c].date("BIRT", "BAPM", "CHR") for c in facts.tree.natural_children(family)]
    days = [d.low for d in dates if d and d.low > gm.OPEN_LOW]
    return (min(days), max(days)) if days else None


def _same_couple(facts: Facts, a: gm.Family, b: gm.Family) -> bool:
    if not (may_be_one(facts, a.husbands[0], b.husbands[0]) and may_be_one(facts, a.wives[0], b.wives[0])):
        return False
    wed_a, wed_b = a.date("MARR"), b.date("MARR")
    if wed_a and wed_b and (wed_a.high < wed_b.low or wed_b.high < wed_a.low):
        return False
    years_a, years_b = _years_active(facts, a), _years_active(facts, b)
    if years_a and years_b:
        return max(years_a[1], years_b[1]) - min(years_a[0], years_b[0]) < 32 * gm.YEAR
    return True


def _couple_groups(facts: Facts) -> Iterator[tuple[bool, list[gm.Family]]]:
    """(same people?, families) for every couple that stands more than once."""
    tree = facts.tree
    couples = [
        f for f in tree.families.values()
        if len(f.husbands) == 1 and len(f.wives) == 1 and f.husbands[0] in tree.people and f.wives[0] in tree.people
    ]
    by_id: dict[tuple, list[gm.Family]] = defaultdict(list)
    by_name: dict[tuple, list[gm.Family]] = defaultdict(list)
    for family in couples:
        husband, wife = (tree.people[p].key for p in (family.husbands[0], family.wives[0]))
        by_id[(family.husbands[0], family.wives[0])].append(family)
        if husband.usable and wife.usable:
            by_name[(husband.full, wife.full)].append(family)
    yield from ((True, group) for group in by_id.values() if len(group) > 1)
    for group in by_name.values():
        yield from ((False, cluster) for cluster in _clusters(group, lambda a, b: _same_couple(facts, a, b)))


def _clusters(items: list, alike: Callable) -> Iterator[list]:
    """Groups in which each member is like every other one."""
    left = list(items)
    while left:
        cluster = [left.pop(0)]
        for item in list(left):
            if all(alike(item, member) for member in cluster):
                cluster.append(item)
                left.remove(item)
        if len(cluster) > 1:
            yield cluster


def duplicate_couple(facts: Facts) -> Iterator[Finding]:
    reported = set()
    for same_ids, families in _couple_groups(facts):
        people = list(dict.fromkeys(p for f in families for p in f.spouses))
        if not same_ids and len(people) == 2 or frozenset(f.id for f in families) in reported:
            continue
        reported.add(frozenset(f.id for f in families))
        weddings = [d.raw if (d := f.date("MARR")) else "no wedding date" for f in families]
        known = [w for w in weddings if w != "no wedding date"]
        score = 50 if same_ids else 28 + 8 * (len(known) > 1) + 6 * (len(people) == 3)
        details = "; ".join(f"{f.id} ({facts.wedding(f)}, {len(f.children)} children)" for f in families)
        lead = "The same two people" if same_ids else "Couples with the same names"
        yield Finding(
            "duplicate-couple", "review", score, people, [f.id for f in families],
            f"{lead} stand as {len(families)} families: {details}: {facts.show(*people)}. Never merge automatically.", weddings,
        )


def _parent_names(facts: Facts, pid: str) -> str:
    for family in facts.homes[pid]:
        keys = [facts.tree.people[p].key for p, _ in facts.tree.parents_in(family)]
        if len(keys) == 2 and all(k.usable for k in keys):
            return " x ".join(sorted(k.full for k in keys))
    return ""


_SAME_EVENT = ((41, "birth", ("BIRT",)), (41, "baptism", ("BAPM", "CHR")), (39, "death", ("DEAT",)), (37, "burial", ("BURI",)))


def _look_alikes(facts: Facts, namesakes: list[str], same_name: bool) -> Iterator[tuple[int, str, str, list[str]]]:
    """(score, what, value, people) for people of one name who share an exact date or the names of both parents."""
    def one(a: str, b: str) -> bool:
        if not may_be_one(facts, a, b) or close_kin(facts, a, b):
            return False
        return same_name or _one_name_fits_the_other(*(facts.tree.people[p].key for p in (a, b))) and bool(_relatives_of_one_name(facts, a, b))

    def apart(a: str, b: str) -> bool:
        """Without an exact date in common: not a brother or sister of the same name, born before or after the other's death."""
        return one(a, b) and not {f.id for f in facts.homes[a]} & {f.id for f in facts.homes[b]} and not outlived(facts, a, b)

    for score, what, tags in _SAME_EVENT:
        by_date: dict[tuple, list[str]] = defaultdict(list)
        for pid in namesakes:
            value = facts.tree.people[pid].date(*tags)
            if value and value.ymd:
                by_date[value.ymd].append(pid)
        for people in by_date.values():
            day = facts.tree.people[people[0]].date(*tags).raw
            yield from ((score, f"{what} date", day, group) for group in _clusters(people, one))
    by_parents: dict[str, list[str]] = defaultdict(list)
    for pid in namesakes:
        if names := _parent_names(facts, pid):
            by_parents[names].append(pid)
    for names, people in by_parents.items():
        yield from ((31, "names of both parents", names, group) for group in _clusters(people, apart))


def _first_names(facts: Facts, ids: Iterable[str]) -> set[str]:
    return {first for pid in ids if (first := facts.tree.people[pid].key.first) and first not in gm.UNKNOWN_WORDS}


def _relatives_of_one_name(facts: Facts, a: str, b: str) -> str:
    """Which close relatives of two people have the same first names: "both parents", "the husband or wife" or ""."""
    parents = [
        {role: _first_names(facts, [p for f in facts.homes[pid] for p, r in facts.tree.parents_in(f) if r == role]) for role in ("father", "mother")}
        for pid in (a, b)
    ]
    if all(parents[0][role] & parents[1][role] for role in ("father", "mother")):
        return "the names of both parents"
    partners = [_first_names(facts, [s for f in facts.marriages[pid] for s in f.spouses if s != pid and s in facts.tree.people]) for pid in (a, b)]
    return "the name of the husband or wife" if partners[0] & partners[1] else ""


def _one_name_fits_the_other(a: gm.NameKey, b: gm.NameKey) -> bool:
    """Every surname of one stands also in the other: "José de Lima" and "José Joaquim de Lima (Cotovia)"."""
    words_a, words_b = ({re.sub(r"[ao]$", "", w) for w in (*key.rest, *key.aside)} for key in (a, b))
    return bool(words_a and words_b) and (words_a <= words_b or words_b <= words_a)


def _namesakes(facts: Facts) -> Iterator[tuple[list[str], bool]]:
    """(people, the full name is the same) for people who may be one: by full name, in one family, or by first name and day."""
    by_name: dict[str, list[str]] = defaultdict(list)
    by_day: dict[tuple, list[str]] = defaultdict(list)
    for person in facts.tree.people.values():
        if person.key.usable:
            by_name[person.key.full].append(person.id)
            for _, what, tags in _SAME_EVENT[:3]:
                value = person.date(*tags)
                if value and value.ymd:
                    by_day[(person.key.first, what, value.ymd)].append(person.id)
    by_family: dict[tuple, list[str]] = defaultdict(list)
    for family in facts.tree.families.values():
        for cid in facts.tree.natural_children(family):
            by_family[(family.id, facts.tree.people[cid].key.first)].append(cid)
    for groups, same_name in ((by_name, True), (by_family, True), (by_day, False)):
        yield from ((group, same_name) for group in groups.values() if len(group) > 1)


def duplicate_person(facts: Facts) -> Iterator[Finding]:
    """The same name and exact date, or the same name and parents. With another surname the relatives must have the same names too."""
    found = list(_repeated_people(facts))
    groups: dict[str, list[set[str]]] = defaultdict(list)
    for finding in found:
        for pid in finding.people:
            groups[pid].append(set(finding.people))
    yield from (f for f in found if not any(set(f.people) < group for group in groups[f.people[0]]))


def _repeated_people(facts: Facts) -> Iterator[Finding]:
    done = _covered_by_couples(facts)
    for namesakes, same_name in _namesakes(facts):
        for score, what, value, people in _look_alikes(facts, namesakes, same_name):
            pairs = {tuple(sorted(pair)) for pair in combinations(people, 2)}
            if pairs <= done:
                continue
            done |= pairs
            shown = f" ({facts.when(people[0], value)})" if what.endswith("date") else ""
            share = ["the name"] if same_name else ["the first name", _relatives_of_one_name(facts, people[0], people[1])]
            *most, last = dict.fromkeys([*share, f"the {what}{shown}"])
            yield Finding(
                "duplicate-person", "review", score if same_name else score - 5, people, [],
                f"{facts.show(*people)} may be one person entered {'twice' if len(people) == 2 else f'{len(people)} times'}: "
                f"they share {', '.join(most)} and {last}. Never merge automatically.", [what, value],
            )


def _covered_by_couples(facts: Facts) -> set[tuple[str, str]]:
    """Pairs that `duplicate-couple` already shows: the spouses, and children of one name in both families."""
    out = set()
    for _, families in _couple_groups(facts):
        for a, b in combinations(families, 2):
            out |= {tuple(sorted(pair)) for pair in ((a.husbands[0], b.husbands[0]), (a.wives[0], b.wives[0]))}
            for x in a.children:
                for y in b.children:
                    if x in facts.tree.people and y in facts.tree.people and facts.tree.people[x].key.first == facts.tree.people[y].key.first:
                        out.add(tuple(sorted((x, y))))
    return out


def same_name_children(facts: Facts) -> Iterator[Finding]:
    """Two children of one couple with one name, no sign that the elder died first, and one of them has a family."""
    for family in facts.tree.families.values():
        by_first: dict[str, list[str]] = defaultdict(list)
        for cid in facts.tree.natural_children(family):
            key = facts.tree.people[cid].key
            if key.first and key.first not in gm.UNKNOWN_WORDS and facts.born(cid):
                by_first[key.first].append(cid)
        for children in by_first.values():
            children.sort(key=lambda c: facts.born(c).low)
            for elder, younger in combinations(children, 2):
                if _may_be_confused(facts, elder, younger):
                    grown, other = (elder, younger) if facts.marriages[elder] else (younger, elder)
                    yield Finding(
                        "same-name-children", "review", 42, [grown, other], [family.id],
                        f"{facts.show(elder)} ({facts.when(elder, facts.born(elder).text)}) and {facts.show(younger)} "
                        f"({facts.when(younger, facts.born(younger).text)}) are children of one couple, and nothing shows that the elder died first. "
                        f"The husband, wife or children stand with {grown}: which of the two grew up?",
                        [facts.born(elder).text, facts.born(younger).text],
                    )


def _may_be_confused(facts: Facts, elder: str, younger: str) -> bool:
    """False for "Maria da Luz" and "Maria José", for "the elder" and "the younger", and when the elder died first."""
    a, b = (facts.tree.people[pid].key for pid in (elder, younger))
    if may_be_one(facts, elder, younger) or a.marks != b.marks or a.rest and b.rest and not _one_name_fits_the_other(a, b):
        return False
    end = facts.died(elder)
    if end and end.high < facts.born(younger).high:
        return False
    return bool(facts.marriages[elder]) != bool(facts.marriages[younger])


def close_kin(facts: Facts, a: str, b: str) -> bool:
    """Parent and child or husband and wife are never one person."""
    return any(b in f.spouses or b in f.children for f in facts.marriages[a]) or any(a in f.children for f in facts.marriages[b])


# --------------------------------------------------------------------------------------
# Relatives named in the text of a record
# --------------------------------------------------------------------------------------

def _sexes(tree: gm.Tree) -> dict[str, str]:
    """First names in this tree with the sex they nearly always have. Anything else is not a first name."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for person in tree.people.values():
        if person.key.first:
            counts[person.key.first][person.sex] += 1
    out = {}
    for first, sexes in counts.items():
        men, women = sexes["M"], sexes["F"]
        out[first] = "M" if men > 9 * women else "F" if women > 9 * men else ""
    return out


def named_relatives(facts: Facts) -> Iterator[Finding]:
    """Parents or a spouse in a note, record text or source title that differ from the linked ones."""
    sexes = _sexes(facts.tree)
    for person in facts.tree.people.values():
        linked = _linked(facts, person)
        found: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
        for text in dict.fromkeys([*person.texts, *(facts.tree.sources.get(s, "") for s in person.sources)]):
            for relation, items in _disagreements(facts, person, linked, sexes, text).items():
                found[relation].extend(items)
        for relation, items in found.items():
            yield _named_finding(facts, person, linked, relation, items)


def _linked(facts: Facts, person: gm.Person) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"father": [], "mother": [], "spouse": []}
    for link in person.famc:
        family = facts.tree.families.get(link.family)
        for pid, role in facts.tree.parents_in(family) if family else ():
            out[role].append(pid)
    out["spouse"] = [s for f in facts.marriages[person.id] for s in f.spouses if s != person.id and s in facts.tree.people]
    return out


def _disagreements(facts: Facts, person: gm.Person, linked: dict, sexes: dict, text: str) -> dict[str, list]:
    """Names in one text that no linked relative has.

    Father, mother and spouse are judged apart: a right father beside a wrong mother is what a second marriage looks like.
    """
    wrong: dict[str, list] = defaultdict(list)
    agreed = set()
    for statement in nr.statements(text):
        if not nr.about(statement, person):
            continue
        for role, name in statement.names:
            key = gm.name_key(name)
            if key.first not in sexes:
                continue  # "son of Generation 11"
            sex = sexes[key.first]
            if role == "spouse" and sex and sex == person.sex:
                continue  # the sentence is about the other half of the couple
            if role != "spouse":  # "Pais: Ana, Manuel" may give the mother first
                role = {"M": "father", "F": "mother"}.get(sex, role)
            answers = [gm.same_first_name(key, gm.name_key(n)) for pid in linked.get(role, ()) for n in facts.tree.people[pid].names]
            if True in answers:
                agreed.add(role)
            elif False in answers:
                wrong[statement.relation].append((role, name, statement.quote))
    left = {relation: [item for item in items if item[0] not in agreed] for relation, items in wrong.items()}
    return {relation: items for relation, items in left.items() if items}


def _named_finding(facts: Facts, person: gm.Person, linked: dict, relation: str, items: list[tuple[str, str, str]]) -> Finding:
    unique: dict[tuple[str, str], str] = {}
    for role, name, _ in sorted(items, key=lambda item: item[0]):
        unique.setdefault((role, gm.name_key(name).first), name)
    named = ", ".join(f"{role} {name}" for (role, _), name in unique.items())
    against = [pid for role in dict.fromkeys(role for role, _ in unique) for pid in dict.fromkeys(linked[role])]
    quote = "" if person.id in facts.living else f" Text: \"{items[0][2][:160]}\""
    named = named if person.id not in facts.living else "somebody else"
    return Finding(
        "note-parents" if relation == "parents" else "note-spouse", "review", (70 if relation == "parents" else 37) + (len(unique) > 1), [person.id, *against], [],
        f"{facts.show(person.id)}: a note or source names {named}, but the tree links {facts.show(*against)}.{quote}",
        [named],
    )


# --------------------------------------------------------------------------------------
# Connection and privacy
# --------------------------------------------------------------------------------------

def unconnected(facts: Facts) -> Iterator[Finding]:
    linked = {pid for f in facts.tree.families.values() if len(set(f.spouses + f.children)) > 1 for pid in f.spouses + f.children}
    for person in facts.tree.people.values():
        if person.id not in linked and not person.associated:
            yield Finding("unconnected", "advice", 30, [person.id], [], f"{facts.show(person.id)} is not linked to anyone.", [])


def latest_births(facts: Facts) -> dict[str, int]:
    """The latest day on which each person can have been born, from own dates and from relatives."""
    tree = facts.tree
    year = int(gm.YEAR)
    latest = {}
    for person in tree.people.values():
        ends = [e.date.high for e in person.events if e.date and e.date.known]
        ends += [d.high - 12 * year for f in facts.marriages[person.id] if (d := f.date("MARR")) and d.known]
        latest[person.id] = min(ends, default=gm.OPEN_HIGH)
    links: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for family in tree.families.values():
        parents = [p for p in family.spouses if p in tree.people]
        for cid in family.children:
            for pid in parents if cid in tree.people else ():
                links[cid].append((pid, -12 * year))
                links[pid].append((cid, 80 * year))
        for a in parents:
            links[a].extend((b, 50 * year) for b in parents if b != a)
    queue = deque(pid for pid, day in latest.items() if day < gm.OPEN_HIGH)
    rounds: Counter = Counter()
    while queue:
        pid = queue.popleft()
        for other, shift in links[pid]:
            if latest[pid] + shift < latest[other] and rounds[other] < 40:  # a loop in the tree must not run for ever
                latest[other] = latest[pid] + shift
                rounds[other] += 1
                queue.append(other)
    return latest


def shown_dead(person: gm.Person) -> bool:
    """A death with a date, place, source or note, or a burial. "Dead: yes" is only what somebody once ticked, and "after 1990" only a last sign of life."""
    return any(e.asserted and not e.bare for e in person.events if e.tag == "DEAT") or person.has("BURI", "CREM", "PROB")


def possibly_living(facts: Facts) -> dict[str, str]:
    """Person ID -> why the person may be alive. Without any date at all, assume alive."""
    cutoff = facts.today - int(LIVING_YEARS * gm.YEAR)
    out = {}
    for pid, day in latest_births(facts).items():
        person = facts.tree.people[pid]
        ticked = person.has("DEAT")
        if shown_dead(person) or day < cutoff or ticked and day >= gm.OPEN_HIGH:
            continue
        own = person.date("BIRT", "BAPM", "CHR")
        if ticked:
            out[pid] = f"only \"dead: yes\" or \"after\", without a date, place or source of the death, and born less than {LIVING_YEARS} years ago"
        elif day >= gm.OPEN_HIGH:
            out[pid] = "no death and no date at all, for this person or any relative"
        elif own:
            out[pid] = f"no death recorded and born less than {LIVING_YEARS} years ago"
        else:
            out[pid] = f"no death and no birth date, and relatives lived less than {LIVING_YEARS} years ago"
    return out


def maybe_living(facts: Facts) -> Iterator[Finding]:
    for pid, reason in facts.living.items():
        yield Finding("maybe-living", "advice", 35, [pid], [], f"{pid} may be living: {reason}.", [])


@dataclass(frozen=True, slots=True)
class Test:
    run: Callable[[Facts], Iterable[Finding]]
    why: str
    settle: str


_ACT = "Open the image of the act"
TESTS: dict[str, Test] = {
    "exchanged-deaths": Test(
        spouse_deaths, "Two namesake or successive spouses easily swap burials, and every later link then rests on the wrong death.",
        f"{_ACT} for both burials. The second marriage usually says \"viúvo de\" or \"widow of\" and names the dead spouse."),
    "event-order": Test(
        event_order, "A person cannot be baptised before birth or marry after death. One date belongs to somebody else or has a wrong digit.",
        f"{_ACT} for both events and compare year, month and names."),
    "birth-baptism-year": Test(
        birth_baptism, "Babies were baptised within days. The same day and month in another year is a copying slip.",
        f"{_ACT}. Take the year from the acts just before and after it."),
    "impossible-date": Test(
        impossible_date, "The day does not exist, so the date was misread or mistyped.", f"{_ACT} and read the day again."),
    "died-as-child": Test(
        died_as_child, "The child that died and the grown person are two people, often brothers or sisters of one name.",
        "Read the burial: whose child was it, and of what age? Then look for a second baptism with the same name and parents."),
    "parent-age": Test(
        parent_age, "The parent and the child are probably from two families with the same names, or one birth is wrong.",
        "If all children are out of range, check the parent's birth or identity. If one is, check that child's link."),
    "born-after-parent-death": Test(
        born_after_parent_death, "The death belongs to a namesake, or the child to another couple.",
        "Look for a second burial under the same name, and read which parents the child's baptism names."),
    "other-marriage": Test(
        other_marriage, "A parent married more than once and the children hang on the wrong marriage. This is the commonest wrong parent link.",
        "Read each child's own baptism and take both parents from it. The later wedding says \"viúvo de\" or \"widower of\"."),
    "wedding-date-copied": Test(
        wedding_date_copied, "One date was probably typed or copied on both events.",
        f"{_ACT} for each event. Keep the date only where an act shows that event."),
    "same-date-relatives": Test(
        same_date_relatives, "One date was probably typed or copied on both people.",
        f"{_ACT} for each person. Keep the date only where an act names that person."),
    "lifespan": Test(
        lifespan, "Such an age is nearly always two people of one name joined together.",
        "Look for another burial or baptism under the same name, and compare the age that the burial gives."),
    "marriage-age": Test(
        marriage_age, "The birth is probably that of a younger namesake.", "Compare the parents in the marriage act with those in the baptism."),
    "births-too-close": Test(
        births_too_close, "One child belongs to another couple of the same names, or one date is wrong.",
        "Read both baptisms: compare the mother's full name, her village and the grandparents."),
    "births-too-far-apart": Test(
        births_too_far_apart, "No mother has children over so many years. Two mothers of one name were joined, or one child belongs to another couple.",
        "Read the first and the last baptism: compare the mother's full name, her village and the grandparents."),
    "born-long-after-wedding": Test(
        born_long_after_wedding, "The child is probably from a later marriage, or a grandchild, or the wedding belongs to a namesake.",
        "Read the child's baptism: which mother does it name? Then check the wedding."),
    "duplicate-couple": Test(
        duplicate_couple, "One household entered twice splits its children. But two couples of one parish can really share both names.",
        "Compare village, grandparents and dates of every child. Merge by hand, only with a record that ties both."),
    "duplicate-person": Test(
        duplicate_person, "One person entered twice splits the family. But namesakes are common.",
        "Compare parents, spouse and village in the acts. Merge by hand, only with a record that ties both."),
    "note-parents": Test(
        named_relatives, "The text and the link disagree: the link is wrong, or the source belongs to a namesake.",
        f"{_ACT} that the note quotes and read which parents it names for this person."),
    "note-spouse": Test(
        named_relatives, "The text and the link disagree: a wrong spouse, a second marriage that is missing, or a source of a namesake.",
        f"{_ACT} that the note quotes and check for a second marriage."),
    "remarried-too-early": Test(
        spouse_deaths, "Where divorce was not possible, a second marriage proves that the first spouse was dead.",
        "Read the second marriage: it names the dead spouse. Then look for the earlier burial."),
    "odd-name": Test(
        odd_name, "Numbers, doubled words and empty names come from typing or import and hide a person from searches. A person called \"Unknown\" gets merged with other unknown people.",
        "Compare the name with the source. Move nicknames and numbers to a note. Remove a placeholder and leave the place empty."),
    "born-before-wedding": Test(
        born_before_wedding, "This can be right. It can also be a wrong year, a second wedding, or children of an earlier wife.",
        "Read the wedding act (\"viúvo\"?) and see which mother the early baptisms name."),
    "late-baptism": Test(
        late_baptism, "Babies were baptised within days or weeks. A long wait often means that one date is wrong or belongs to another child.",
        f"{_ACT}: it usually gives the day of birth."),
    "same-name-children": Test(
        same_name_children, "Parents used a name again when a child died, and sometimes while it lived. The grown person can be either child.",
        "Look for the burial of the elder child, and for an age in the wedding or burial of the grown person. Until then write: parents proved, birth date not."),
    "unconnected": Test(
        unconnected, "A person without any link is left over from a merge, or waits for research.", "Link the person with a source, or note why the record stays."),
    "maybe-living": Test(
        maybe_living, "Names and dates of living people must never be published.", "Find a death record, or keep the person private."),
    "birth-is-baptism": Test(
        birth_baptism, "Often the baptism date was typed in both fields. It can be right when a weak baby was baptised at once.",
        f"{_ACT}: it usually says \"nasceu a\" (born on) with an earlier day."),
}
LEVELS = ("error", "review", "advice")

# How many findings of each kind led to a correction in one real tree: an import of 14,322 people, compared with the same
# tree after seven weeks of work in the registers. (level, found, corrected). The true share is higher: some still wait.
MEASURED: dict[str, tuple[tuple[str, int, int], ...]] = {
    "exchanged-deaths": (("error", 1, 1),),
    "event-order": (("error", 120, 119), ("review", 8, 8)),
    "birth-baptism-year": (("error", 4, 2),),
    "died-as-child": (("error", 6, 6),),
    "parent-age": (("error", 132, 126), ("review", 53, 43)),
    "born-after-parent-death": (("error", 64, 64), ("review", 3, 3)),
    "other-marriage": (("review", 69, 47), ("advice", 25, 9)),
    "wedding-date-copied": (("error", 9, 9), ("review", 10, 4)),
    "same-date-relatives": (("error", 24, 21), ("review", 144, 53)),
    "lifespan": (("error", 9, 9), ("review", 2, 2)),
    "marriage-age": (("error", 9, 9), ("review", 14, 9), ("advice", 24, 9)),
    "births-too-close": (("error", 30, 27), ("review", 13, 9)),
    "births-too-far-apart": (("error", 51, 49), ("review", 32, 18)),
    "born-long-after-wedding": (("review", 28, 22),),
    "note-parents": (("review", 158, 111),),
    "note-spouse": (("review", 35, 13),),
    "remarried-too-early": (("review", 16, 5), ("advice", 6, 3)),
    "born-before-wedding": (("review", 110, 79), ("advice", 16, 6)),
    "late-baptism": (("review", 39, 21),),
    "same-name-children": (("review", 38, 16),),
    "birth-is-baptism": (("advice", 241, 65),),
}
MEANING = (
    "Each finding shows a conflict, not which side is wrong: the date, the link or the relative can be the wrong one. "
    "Change only what an act contradicts."
)
LIMITS = (
    "No finding is no proof that a tree is right. In one real import all tests together flagged 322 of 566 parent links that were "
    "later corrected. Only the acts show the rest."
)


def weight(test: str, level: str = "") -> str:
    """How often findings of this kind led to a correction in the measured tree."""
    parts = [f"{fixed} of {found}{'' if level else f' ({name})'}" for name, found, fixed in MEASURED.get(test, ()) if level in ("", name)]
    return f"In one real tree {', '.join(parts)} of these were later corrected." if parts else ""
