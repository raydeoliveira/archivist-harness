#!/usr/bin/env python3
"""Does the website show what you uploaded? `archivist readback FILE.ged [EXPORT.ged] [--root PERSON]`

With one file: the numbers that the website must show, and the people whom it may hide as living although they died long ago.
With two files: compares the file that you uploaded with the tree that you exported from the website. It finds people, dates,
places, parents, partners, sources and notes that were lost or changed. It also shows what changed between two editions of
your own tree: give the old one first. Record numbers differ from site to site and from edition to edition, so people are
matched by name, dates, places and relatives, never by their number alone.
The first list is what to correct first: other parents, dates that contradict the file, the day of a baptism as a birthday, a limit ("before 1700")
as the date itself. What is missing or less exact comes after it. With --root it goes up both trees from one person and compares only this person and the ancestors.
People who may be living are never named. Where the website hides them, that is right and no difference.
Exit code 0: nothing differs. 1: something differs. 2: nothing could be compared.
An export does not say who appears as living. Look at those people on the website itself.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Container, Iterable, Iterator
import datetime as dt
from functools import cached_property
import json
from pathlib import Path
import re
import sys
from typing import Any
import unicodedata

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import given_up as gu  # noqa: E402
import harness_io as hio  # noqa: E402
import tree_check as tc  # noqa: E402
import tree_rules as tr  # noqa: E402

NOTHING = "Nothing was compared."
SHOWN = 10  # examples of one kind that are printed; --json lists them all
SHOWN_FIRST = 50  # the same for the list of what to correct first
EVENTS = {"birth": ("BIRT",), "baptism": ("BAPM", "CHR"), "death": ("DEAT",), "burial": ("BURI", "CREM")}
WEDDING = ("MARR",)
KINDS = {
    "parents": "Parents", "partners": "Husbands and wives", "name": "Names", "sex": "Male or female", "birth": "Births", "baptism": "Baptisms", "death": "Deaths", "burial": "Burials", "wedding": "Weddings", "mark": "Marks of death", "place": "Places",
    "sources": "Sources", "notes": "Notes and details of sources",
}
_KIND_OF = {tag: kind for kind, tags in EVENTS.items() for tag in tags}
# How a date or a relative differs, the worst first. Correct what is wrong on the website before you add what is missing.
WAYS = {
    "contradicts": "contradicts the file", "given up": "the file has given up this date or put it on hold", "other name": "another name, perhaps another person", "other event": "the day of the {day}", "limit as date": "a limit or an estimate as the date itself",
    "second card": "the same name on a second card", "missing": "missing in the export", "differs": "differs in another way",
    "less exact": "less exact in the export", "more exact": "more exact in the export", "only there": "only in the export",
}
WRONG = ("contradicts", "given up", "other name", "other event", "limit as date")
_FITS = ("differs", "more exact", "only there")  # such a date fits the file, or the file has none. So nobody sees that it is an old mistake
SEX = {"M": "male", "F": "female"}
_RANK = {way: number for number, way in enumerate(WAYS)}
OTHER_DAY = {"birth": "baptism", "baptism": "birth", "death": "burial", "burial": "death"}
_HIDDEN = re.compile(r"\b(?:living|private|hidden|confidential|viv[oa]|viviente|vivante?|privad[oa]|privée?|privat|lebend)\b", re.IGNORECASE)


# --------------------------------------------------------------------------------------
# One tree
# --------------------------------------------------------------------------------------

class Side:
    """One of the two trees, with the relatives of each person."""

    def __init__(self, facts: tr.Facts) -> None:
        self.facts, self.tree, self.people = facts, facts.tree, facts.tree.people

    @cached_property
    def kin(self) -> dict[str, dict[str, list[str]]]:
        """ID -> parents, partners and children."""
        out: dict[str, dict[str, list[str]]] = {pid: {"parents": [], "partners": [], "children": []} for pid in self.people}
        for family in self.tree.families.values():
            couple, children = self.known(family.spouses), self.known(family.children)
            for pid in couple:
                out[pid]["partners"] += [p for p in couple if p != pid]
                out[pid]["children"] += children
            for pid in children:
                out[pid]["parents"] += couple
        return out

    @cached_property
    def parents(self) -> dict[str, dict[str, list[str]]]:
        """ID -> fathers and mothers. Somebody can have two of them, when two families claim the child."""
        out: dict[str, dict[str, list[str]]] = {pid: {"father": [], "mother": []} for pid in self.people}
        for family in self.tree.families.values():
            for parent, role in self.tree.parents_in(family):
                for pid in self.known(family.children):
                    out[pid][role] += [parent] if parent not in out[pid][role] else []
        return out

    @cached_property
    def couples(self) -> dict[frozenset[str], list[gm.Family]]:
        """A couple -> its family records. Some couples have two."""
        out: dict[frozenset[str], list[gm.Family]] = defaultdict(list)
        for family in self.tree.families.values():
            if couple := self.known(family.spouses):
                out[frozenset(couple)].append(family)
        return out

    def known(self, ids: Iterable[str]) -> list[str]:
        return [pid for pid in dict.fromkeys(ids) if pid in self.people]

    def name(self, pid: str) -> str:
        return "(may be living)" if pid in self.facts.living else self.facts.name(pid) or "(name not shown)" if self.people[pid].names else "(no name)"

    def born_recently(self, pid: str) -> bool:
        return pid in self.facts.living and bool(self.people[pid].date("BIRT", "BAPM", "CHR"))

    def without_dates(self) -> list[str]:
        """People who died long ago, but without a date of birth or death. Some websites take them for living and hide them."""
        return [pid for pid, person in self.people.items() if pid not in self.facts.living and not person.date("BIRT", "DEAT")]

    def counts(self, only: Iterable[str] | None = None) -> dict[str, int]:
        """What can be counted on a website as well. With `only`, these people and the couples among them."""
        ids = self.people.keys() if only is None else set(only)
        out = {"people": len(ids)}
        out |= {f"{kind}s with a date": sum(1 for pid in ids if self.people[pid].date(*tags)) for kind, tags in EVENTS.items()}
        couples = {couple: families for couple, families in self.couples.items() if couple <= ids}
        return out | {
            "weddings with a date": sum(len({_day(day) for family in families if (day := family.date(*WEDDING))}) for families in couples.values()),
            "couples": sum(1 for couple in couples if len(couple) > 1),
            "people with parents": sum(1 for pid in ids if self.kin[pid]["parents"]),
        }

    def card(self, person: gm.Person) -> tuple[Any, ...]:
        """All that makes two cards equal: name, dates, places, and the names of the relatives."""
        kin = self.kin[person.id].values()
        return (person.key.full, frozenset(_dated(person)), tuple(sorted(map(_plain, _places(person)))), *(tuple(sorted(self.people[p].key.full for p in ids)) for ids in kin))


def _day(value: gm.DateValue) -> tuple[Any, ...]:
    """Two spellings of one date are equal: "4 MAY 1722" and "4 May 1722", "ABT 1700" and "Abt. 1700"."""
    return (value.low, value.high, value.approx) if value.known else (" ".join(value.raw.upper().split()),)


def _facts(person: gm.Person) -> set[tuple[Any, ...]]:
    """(event, day) for each date of a person."""
    return {(_KIND_OF.get(event.tag, event.tag), *_day(event.date)) for event in person.events if event.date}


def _dated(person: gm.Person) -> set[tuple[Any, ...]]:
    """The same together with the name."""
    return {(person.key.full, *fact) for fact in _facts(person)}


def _exact(fact: tuple[Any, ...]) -> bool:
    """One certain day, not "about 1700"."""
    return len(fact) == 4 and fact[1] == fact[2]


def _places(item: gm.Person | gm.Family) -> list[str]:
    return [value for tag, value in item.fields if tag == "PLAC"]


def _plain(text: str) -> str:
    return re.sub(r"[\s,;.]+", " ", unicodedata.normalize("NFC", text)).strip().casefold()


# --------------------------------------------------------------------------------------
# Who is who
# --------------------------------------------------------------------------------------

def match(file: Side, export: Side, sure: dict[str, str] | None = None) -> dict[str, str]:
    """ID in the file -> ID in the export. `sure` holds pairs that are known already.
    The surest signs come first: equal cards, then the most days in common, then a relative who is matched already, then estimates and limits such as "about 1700".
    A record number counts only where most numbers were kept and the name is the same, and first only where no date speaks against it: numbers can move between two namesakes.
    Most, not all: in two real exports of 15,000 people one name in ten had been corrected since, and the numbers were still the same."""
    same = [pid for pid, person in file.people.items() if pid in export.people and person.key.full == export.people[pid].key.full]
    kept = same if len(same) >= 0.8 * min(len(file.people), len(export.people)) else []
    pairs = dict(sure or {})
    known = set(pairs.values())
    pairs |= {pid: pid for pid in kept if pid not in pairs and pid not in known and _dated(file.people[pid]) & _dated(export.people[pid])}

    def by_number(_file: Side, _export: Side, pairs: dict[str, str]) -> dict[str, str]:
        taken = set(pairs.values())
        return {pid: pid for pid in kept if pid not in pairs and pid not in taken}

    def by_number_and_dates(_file: Side, _export: Side, pairs: dict[str, str]) -> dict[str, str]:
        return {pid: pid for pid in by_number(file, export, pairs) if not _contradict(file.people[pid], export.people[pid])}

    steps = (_equal_cards, _by_days, _by_days_and_first_name, _by_relatives, by_number_and_dates, _by_renamed_relatives, _by_dates, by_number, _by_name)
    while found := next(filter(None, (step(file, export, pairs) for step in steps)), None):
        pairs |= found
    return pairs


def same_people(private: tr.Facts, copy: tr.Facts) -> dict[str, str]:
    """ID in a private tree -> the same person in a copy of it. A copy often has other numbers, and in one village three men can have one name."""
    return match(Side(private), Side(copy))


def up_the_line(file: Side, export: Side, starts: dict[str, str], sure: dict[str, str]) -> dict[str, str]:
    """Father with father and mother with mother, from one or more people upward. The same place in the line is the surest sign of all, also when somebody
    stands in the tree twice or is written in another way. It goes no further where somebody else stands. `sure` holds the pairs of the whole trees."""
    pairs, waiting, back = dict(starts), list(starts), {other: pid for pid, other in sure.items()}
    for pid in waiting:
        for role, here in file.parents[pid].items():
            taken = set(pairs.values())
            there = [q for q in export.parents[pairs[pid]][role] if q not in taken]
            found = _one_to_one({p: Counter({q: points for q in there if (points := _alike(file.people[p], export.people[q])) and not _somebody_else(file, export, sure, back, p, q)})
                                 for p in here if p not in pairs})
            pairs |= found
            waiting += found
    return pairs


def _alike(a: gm.Person, b: gm.Person) -> int:
    """0: somebody else. 1: a name is missing or hidden. 2: probably the same person. 3: the same name.
    Names are corrected and translated: another first name with the same day of birth or death is the same person. Another surname with other dates is somebody else."""
    if {a.sex, b.sex} == {"M", "F"}:
        return 0
    if a.key.full == b.key.full:
        return 3
    same, common = gm.same_first_name(_given(a), _given(b)), _facts(a) & _facts(b)
    if same is None or _HIDDEN.search(b.name):
        return 1
    if any(map(_exact, common)):
        return 2
    return 2 if same and (common or not _another_life(a, b)) else 0


def _given(person: gm.Person) -> gm.NameKey:
    """Only the first names. António Jorge is the son of a Jorge, not another spelling of Jorge Fernandes."""
    given = gm.name_parts(person.names[0])[0] if person.names else ""
    return gm.name_key(given) if given else person.key


def _another_name(a: gm.Person, b: gm.Person) -> bool:
    """Other first names, or no surname in common. A correction looks like this, and so does another person."""
    if gm.same_first_name(_given(a), _given(b)) is False:
        return True
    ours, theirs = ([word for word in (*person.key.words, *person.key.aside) if word and word not in _given(person).words] for person in (a, b))
    return bool(ours and theirs) and not any(gm.alike(x, y) for x in ours for y in theirs)


def _another_life(a: gm.Person, b: gm.Person) -> bool:
    """Years lie between two births or two deaths, and nothing else is near. A wrong day or month alone does not make another person."""
    gaps = [max(y.low - x.high, x.low - y.high, 0) for tags in EVENTS.values() if (x := a.date(*tags)) and (y := b.date(*tags)) and max(x.high - x.low, y.high - y.low) < 25 * 366]
    return bool(gaps) and max(gaps) > 2 * 366 and min(gaps) > 366


def _contradict(a: gm.Person, b: gm.Person) -> bool:
    """A birth, baptism, death or burial that cannot be one and the same on both cards."""
    dates = [(a.date(*tags), b.date(*tags)) for tags in EVENTS.values()]
    return any(x and y and (x.high < y.low or y.high < x.low) for x, y in dates)


def _somebody_else(file: Side, export: Side, pairs: dict[str, str], back: dict[str, str], p: str, q: str) -> bool:
    """The card q has the dates of another person of the file, a namesake or somebody of the same line. Or p has the dates of somebody in the line of q.
    Then a generation is missing on one side, or the wrong namesake took the place. In a line with three men of one name nothing else shows it."""
    a, b = file.people[p], export.people[q]
    if _dated(a) & _dated(b):
        return False
    twin = back.get(q, p)
    if twin != p and _dated(file.people[twin]) & _dated(b) and (_contradict(a, file.people[twin]) or _in_one_line(file, p, twin)):
        return True
    twin = pairs.get(p, q)
    return twin != q and bool(_dated(a) & _dated(export.people[twin])) and _in_one_line(export, q, twin)


def _in_one_line(side: Side, one: str, two: str) -> bool:
    return two in tc.ancestors(side.tree, one) or one in tc.ancestors(side.tree, two)


def _open(side: Side, taken: Iterable[str]) -> list[gm.Person]:
    taken = set(taken)
    return [person for pid, person in side.people.items() if pid not in taken]


def _equal_cards(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    """Two people with equal cards on both sides are matched in their order. It makes no difference which is which."""
    waiting: dict[tuple[Any, ...], list[str]] = defaultdict(list)
    for person in reversed(_open(export, pairs.values())):
        waiting[export.card(person)].append(person.id)
    return {person.id: waiting[card].pop() for person in _open(file, pairs) if person.key.full.strip() and waiting.get(card := file.card(person))}


def _by_dates(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    return _in_common(file, export, pairs, _dated)


def _by_days(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    return _in_common(file, export, pairs, lambda person: {fact for fact in _dated(person) if _exact(fact[1:])})


def _by_days_and_first_name(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    """The surname was corrected, or the website wrote something into it."""
    found = _in_common(file, export, pairs, lambda person: {(_given(person).first, *fact) for fact in _facts(person) if _exact(fact)})
    return {pid: other for pid, other in found.items() if _alike(file.people[pid], export.people[other]) > 1}


def _in_common(file: Side, export: Side, pairs: dict[str, str], signs: Callable[[gm.Person], set[tuple[Any, ...]]]) -> dict[str, str]:
    """Who has the most signs in common with whom."""
    there: dict[tuple[Any, ...], list[str]] = defaultdict(list)
    for person in _open(export, pairs.values()):
        for sign in signs(person):
            there[sign].append(person.id)
    return _one_to_one({person.id: Counter(other for sign in signs(person) for other in there.get(sign, ())) for person in _open(file, pairs)})


def _by_relatives(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    """One name in the same place beside the same relative."""
    return _beside(file, export, pairs, lambda p, q, alone: int(file.people[p].key.full == export.people[q].key.full))


def _by_renamed_relatives(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    """The same place, and the website changed the name: in "Manuel de Oliveira (10th great-grandfather)" the first name counts. A name that it hid, as in "Living Papoila", counts when nobody else stands there."""
    def points(p: str, q: str, alone: bool) -> int:
        number = _alike(file.people[p], export.people[q])
        return number if number > 1 or alone else 0
    return _beside(file, export, pairs, points)


def _beside(file: Side, export: Side, pairs: dict[str, str], points: Callable[[str, str, bool], int]) -> dict[str, str]:
    """People beside a relative who is matched already. `points` rates one pair; it also hears whether these two are the only ones left there."""
    taken = set(pairs.values())
    found: dict[str, Counter[str]] = defaultdict(Counter)
    for pid, other in pairs.items():
        for role, ids in file.kin[pid].items():
            here, there = [p for p in ids if p not in pairs], [q for q in export.kin[other][role] if q not in taken]
            for p in here:
                found[p].update({q: number for q in there if (number := points(p, q, len(here) == len(there) == 1))})
    return _one_to_one(found)


def _by_name(file: Side, export: Side, pairs: dict[str, str]) -> dict[str, str]:
    """All dates and relatives differ, but nobody else on either side is left with that name, and the two can have lived at one time."""
    here, there = ({name: ids for name, ids in _names(people).items() if len(ids) == 1} for people in (_open(file, pairs), _open(export, pairs.values())))
    return {ids[0]: there[name][0] for name, ids in here.items() if name in there and not _lived_apart(file.people[ids[0]], export.people[there[name][0]])}


def _lived_apart(a: gm.Person, b: gm.Person) -> bool:
    """One had died before the other was born, or a generation lies between their births or their deaths. Then an equal name proves nothing."""
    far, end = 30 * 366, ("DEAT", "BURI", "CREM")
    for x, y in ((a, b), (b, a)):
        if any(one and two and one.high + gap < two.low for one, two, gap in (
                (x.date(*end), y.born_or_baptized(), 0), (x.born_or_baptized(), y.born_or_baptized(), far), (x.date(*end), y.date(*end), far))):
            return True
    return False


def _names(people: list[gm.Person]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for person in people:
        if person.key.full.strip():
            out[person.key.full].append(person.id)
    return out


def _one_to_one(candidates: dict[str, Counter[str]]) -> dict[str, str]:
    """Pairs in which each side is the only best answer for the other."""
    back: dict[str, Counter[str]] = defaultdict(Counter)
    for pid, others in candidates.items():
        for other, points in others.items():
            back[other][pid] = points
    best = {pid: _best(others) for pid, others in candidates.items() if others}
    return {pid: others[0] for pid, others in best.items() if len(others) == 1 and _best(back[others[0]]) == [pid]}


def _best(points: Counter[str]) -> list[str]:
    return [name for name, number in points.items() if number == max(points.values())]


# --------------------------------------------------------------------------------------
# What differs
# --------------------------------------------------------------------------------------

class Comparison:
    """Two trees, and who is who in them."""

    def __init__(self, file: Side, export: Side, pairs: dict[str, str]) -> None:
        self.file, self.export, self.pairs = file, export, pairs
        self.back = {other: pid for pid, other in pairs.items()}

    def hidden(self, pid: str) -> bool:
        """The website shows "Living" or "Private" in place of the name."""
        return bool(_HIDDEN.search(self.export.people[self.pairs[pid]].name)) and not _HIDDEN.search(self.file.people[pid].name)

    def nameless(self, other: str) -> bool:
        """A card such as "Living Papoila" that belongs to nobody whom the file names."""
        return other not in self.back and bool(_HIDDEN.search(self.export.people[other].name))

    @cached_property
    def quiet(self) -> set[str]:
        """People who may be living and whom the website hides or leaves out. That is right. If it shows other living people, a missing one is a loss."""
        shows_them = any(not _HIDDEN.search(self.export.people[pid].name) for pid in self.export.facts.living)
        return {pid for pid in self.file.facts.living if (self.hidden(pid) if pid in self.pairs else not shows_them)}

    def private(self, pid: str) -> bool:
        """Names and dates of people who may be living stay out of every report, also when only one of the two trees shows it."""
        return pid in self.file.facts.living or pid in self.pairs and self.export.born_recently(self.pairs[pid])

    def differences(self, line: Container[str] = ()) -> Iterator[dict[str, str]]:
        """One row for each fact that differs, for everybody who stands on both sides. Dates and relatives have a "way", one of WAYS. A wedding stands with the partner who is in `line`."""
        file, export, pairs = self.file, self.export, self.pairs
        for pid, other in pairs.items():
            yield from self._relatives(pid, other)
            if pid in self.quiet:
                continue
            a, b = file.people[pid], export.people[other]
            if _plain(a.name) != _plain(b.name):
                yield self._row("name", pid, self._words(a.name), self._words(b.name) or "nothing", "missing" if self.hidden(pid) else "other name" if _another_name(a, b) else "differs")
            if a.sex in SEX and a.sex != b.sex:
                yield self._row("sex", pid, SEX[a.sex], SEX.get(b.sex, "nothing"), "contradicts" if b.sex in SEX else "missing")
            for kind, tags in EVENTS.items():
                other_days = {_day(e.date) for e in a.events if e.tag in EVENTS[OTHER_DAY[kind]] and e.date}
                if values := _dates_differ(a.events, b.events, tags, other_days, _old_date((a,), a.texts)):
                    yield self._row(kind, pid, *values)
            if a.has("DEAT", "BURI", "CREM") and not b.has("DEAT", "BURI", "CREM"):
                yield self._row("mark", pid, "dead", "nothing")
            if values := _places_differ(_places(a), _places(b)):
                yield self._row("place", pid, *values)
            if len(b.cited) < len(a.cited):
                yield self._row("sources", pid, hio.count(len(a.cited), "source line"), hio.count(len(b.cited), "source line"))
            old_length, new_length = (sum(len(_plain(text)) for text in person.texts) for person in (a, b))
            if new_length < 0.9 * old_length:
                yield self._row("notes", pid, f"{old_length:,} letters", f"{new_length:,} letters")
        for couple, families in file.couples.items():
            others = export.couples.get(frozenset(pairs.get(pid, "") for pid in couple))
            if not others or couple & self.quiet:
                continue  # a lost partner is on the list already
            both = file.known(families[0].spouses)
            pid = next((p for p in both if p in line), both[0])
            partner = [p for p in both if p != pid]
            told = [text for owner in (*families, *(file.people[p] for p in both)) for text in owner.texts]
            if values := _dates_differ((e for f in families for e in f.events), (e for f in others for e in f.events), WEDDING, old_date=_old_date(families, told)):
                yield self._row("wedding", pid, *values, partner=partner)
            if values := _places_differ([place for f in families for place in _places(f)], [place for f in others for place in _places(f)]):
                yield self._row("place", pid, f"wedding: {values[0]}", values[1], partner=partner)
            cited = [sum(len(f.cited) for f in side) for side in (families, others)]
            if cited[1] < cited[0]:
                yield self._row("sources", pid, f"wedding: {hio.count(cited[0], 'source line')}", hio.count(cited[1], "source line"), partner=partner)

    def _row(self, kind: str, pid: str, old: str, new: str, way: str = "", partner: Iterable[str] = ()) -> dict[str, str]:
        partner = list(partner)
        if any(map(self.private, (pid, *partner))):
            old = new = "hidden"
        row = {"kind": kind, "id": pid, "id_in_the_export": self.pairs[pid], "name": self._here(pid), "file": old, "export": new}
        return row | ({"with": self._here(partner[0])} if partner else {}) | ({"way": way} if way else {})

    # Relatives -----------------------------------------------------------------------

    def _relatives(self, pid: str, other: str) -> Iterator[dict[str, str]]:
        """Father and mother one by one: another father is wrong, a mother whom only one side knows is not. Husbands and wives can be several, so another one is only somebody more."""
        for kind, old, new in (("parents", self.file.parents[pid], self.export.parents[other]),
                               ("partners", {"": self.file.kin[pid]["partners"]}, {"": self.export.kin[other]["partners"]})):
            here, there = (list(dict.fromkeys(p for ids in roles.values() for p in ids)) for roles in (old, new))
            lost = [p for p in here if self.pairs.get(p) not in there and p not in self.quiet]
            added = [q for q in there if (self.back[q] not in here if q in self.back else not self.nameless(q))]
            ways = [self._way(pid, other, role, *([p for p in part if p in ids] for part, ids in ((here, old[role]), (lost, old[role]), (added, new[role])))) for role in old]
            if way := min(filter(None, ways), key=_RANK.__getitem__, default=""):
                texts = [" and ".join(map(name, ids)) or "nobody" for name, ids in ((self._here, here), (self._there, there))]
                if texts[0] == texts[1] or way == "second card":  # only the record numbers tell the two cards apart
                    texts = [" and ".join(f"{name(p)} ({p})" for p in ids) for name, ids in ((self._here, here), (self._there, there))]
                remarks = [f"{self._here(p)} stands in the export already: {self.pairs[p]}." for p in lost if p in self.pairs]
                remarks += [f"{self._there(q)} stands in the file as well: {self.back[q]}." for q in added if q in self.back]
                yield self._row(kind, pid, *texts, way) | ({"remark": " ".join(remarks)} if remarks else {})

    def _way(self, pid: str, other: str, role: str, here: list[str], lost: list[str], added: list[str]) -> str:
        """How the people in one role differ: `lost` stand only in the file, `added` only in the export."""
        others = [q for q in added if not any(self._second_card(p, q) for p in here)]
        gone = [p for p in lost if not any(self._second_card(p, q) for q in added)]
        if others and (here if role else self._one_wedding(pid, other, gone, others)):
            return "contradicts"
        return "missing" if gone else "only there" if others else "second card" if lost or added else ""

    def _second_card(self, p: str, q: str) -> bool:
        """The same person, who stands in one of the trees twice."""
        a, b = self.file.people[p], self.export.people[q]
        return _alike(a, b) > 1 and not _contradict(a, b) and not _somebody_else(self.file, self.export, self.pairs, self.back, p, q)

    def _one_wedding(self, pid: str, other: str, here: list[str], there: list[str]) -> bool:
        """Two different partners with one and the same wedding day."""
        days = [{_day(e.date) for who in ids for f in side.couples.get(frozenset((me, who)), ()) for e in f.events if e.tag in WEDDING and e.date and e.date.exact}
                for side, me, ids in ((self.file, pid, here), (self.export, other, there))]
        return bool(days[0] & days[1])

    def _here(self, pid: str) -> str:
        return "(may be living)" if self.private(pid) else self.file.name(pid)

    def _there(self, other: str) -> str:
        """The website may show somebody as living whom the file knows to be dead for 300 years."""
        if other not in self.back:
            return self.export.name(other)
        return "(may be living)" if self.private(self.back[other]) else self._words(self.export.people[other].name)

    def _words(self, name: str) -> str:
        """A name as one of the two trees has it, unless it also names somebody who may be living, such as "Rosa mother of Lia Ventoinha"."""
        strangers = any(other not in self.back or self.private(self.back[other]) for other in self.export.facts.living_names.people(name))
        return "(name not shown)" if strangers or self.file.facts.living_names.people(name) else name


def _old_date(owners: Iterable[gm.Person | gm.Family], texts: list[str]) -> Callable[[gm.DateValue, tuple[str, ...], list[gm.DateValue]], bool]:
    """Does the file keep this date only as an old one, such as _PREVIOUS_DATE, or does a note say that it was wrong?"""
    kept = [(tag, _day(date)) for owner in owners for tag, date in owner.unused_dates]

    def gave_up(date: gm.DateValue, tags: tuple[str, ...], now: list[gm.DateValue]) -> bool:
        return date.known and (any((tag, _day(date)) in kept for tag in tags) or any(gu.against(text, tag, date, now) for tag in tags if tag in gu.EVENTS for text in texts))
    return gave_up


def _dates_differ(here: Iterable[gm.Event], there: Iterable[gm.Event], tags: tuple[str, ...], other_days: Container[tuple[Any, ...]] = (),
                  old_date: Callable[[gm.DateValue, tuple[str, ...], list[gm.DateValue]], bool] = lambda *_: False) -> tuple[str, str, str] | None:
    """(the dates in the file, the dates in the export, how they differ), or None when they are equal."""
    old, new = ({_day(event.date): event.date for event in events if event.tag in tags and event.date and event.date.raw.strip()} for events in (here, there))
    if old.keys() == new.keys():
        return None
    texts = (" and ".join(value.raw for value in values.values()) or "nothing" for values in (old, new))
    added, now = [new[day] for day in new if day not in old], [*old.values()]
    if tags == WEDDING:  # a couple can marry twice, at the registry and in church
        old = {day: value for day, value in old.items() if day not in new}
    ways = ["other event" if b.exact and _day(b) in other_days else max((_way(a, b) for a in old.values()), key=_RANK.__getitem__, default="only there") for b in added]
    ways = ["given up" if way in _FITS and old_date(b, tags, now) else way for way, b in zip(ways, added)]
    return *texts, min(ways, key=_RANK.__getitem__, default="missing")


def _way(a: gm.DateValue, b: gm.DateValue) -> str:
    """How the date b of the export differs from the date a of the file."""
    if not a.known or not b.known:
        return "differs"
    if _limit_as_date(a, b):
        return "limit as date"
    if a.high < b.low or b.high < a.low or _before_and_after(a, b):
        return "contradicts"
    if b.low <= a.low and a.high <= b.high:
        return "less exact"
    return "more exact" if a.low <= b.low and b.high <= a.high else "differs"


def _limit_as_date(a: gm.DateValue, b: gm.DateValue) -> bool:
    """The file says "before 12 May 1722", "about 1700" or "between 1700 and 1710". The export gives that day, or its year, as the date itself."""
    if a.exact or b.approx or _named(b) != [(b.low, b.high)]:
        return False
    if a.approx:
        return (b.low, b.high) in _named(a)
    return any(b.low <= low and high <= b.high for low, high in _named(a)) and not b.low <= a.low <= a.high <= b.high


def _before_and_after(a: gm.DateValue, b: gm.DateValue) -> bool:
    """ "Before 1700" and "after 1700" meet in that year, but they contradict each other."""
    ends = {(x.low == gm.OPEN_LOW, x.high == gm.OPEN_HIGH) for x in (a, b)}
    return ends == {(True, False), (False, True)} and _named(a) == _named(b)


def _named(value: gm.DateValue) -> list[tuple[int, int]]:
    """First and last day of each date in the text: "before 1700" names 1700, "between 1700 and 1710" names both years."""
    return [(x.low, x.high) for x in gm.dates_named(value.raw)]


def _places_differ(here: list[str], there: list[str]) -> tuple[str, str] | None:
    """Only a place that the file has and the export has not. What a website adds is not a loss."""
    left = Counter(map(_plain, there))
    lost = []
    for place in here:
        if left[_plain(place)] > 0:
            left[_plain(place)] -= 1
        else:
            lost.append(place)
    return ("; ".join(lost), "; ".join(place for place in there if left[_plain(place)] > 0) or "nothing") if lost else None


def compare(file: Side, export: Side, root: str = "") -> dict[str, Any]:
    """With `root`, only this person and the ancestors, the nearest first."""
    pairs, start = match(file, export), tc.person_id(file.tree, root) if root else ""
    here, there = list(file.people), list(export.people)
    if start:
        here, starts = list(tc.ancestors(file.tree, start)), _starts(file, pairs, start)
        if not starts:
            raise ValueError(f"{NOTHING} {start} {file.name(start)} was not found in the export, and no ancestor either. Give --root somebody who stands in both.")
        pairs = match(file, export, up_the_line(file, export, {pid: pairs[pid] for pid in starts}, pairs))
        there = list(dict.fromkeys(other for pid in starts for other in tc.ancestors(export.tree, pairs[pid])))
    both, place = Comparison(file, export, pairs), {pid: number for number, pid in enumerate(here)}
    rows = sorted((row for row in both.differences(place) if row["id"] in place), key=lambda row: (_RANK.get(row.get("way", ""), 0), place[row["id"]]))
    shown, shown_there = [pid for pid in here if pid not in both.quiet], [q for q in there if both.back.get(q) not in both.quiet and not both.nameless(q)]
    counts = [side.counts(ids) | ({} if start else {"sources": len(side.tree.sources)}) for side, ids in ((file, shown), (export, shown_there))]
    return {
        "file": counts[0], "export": counts[1], "matched": sum(1 for pid in shown if pid in pairs),
        "only_in_the_file": [pid for pid in shown if pid not in pairs], "only_in_the_export": [q for q in shown_there if q not in both.back],
        "hidden_in_the_export": [pid for pid in shown if pid in pairs and both.hidden(pid)], "living_left_out": len(here) - len(shown),
        "correct_first": sorted((row for row in rows if row.get("way") in WRONG), key=lambda row: (min(list(KINDS).index(row["kind"]), 2), place[row["id"]])),
        "differences": {kind: found for kind in KINDS if (found := [{key: value for key, value in row.items() if key != "kind"} for row in rows if row["kind"] == kind])},
        "ways": {way: words.format(day="baptism, the burial or another event") for way, words in WAYS.items() if any(row.get("way") == way for row in rows)},
        "look_at_on_the_website": [pid for pid in file.without_dates() if pid in place],
    } | ({"root": start} if start else {})


def _starts(file: Side, pairs: dict[str, str], root: str) -> list[str]:
    """The person, or else the nearest ancestors who stand in both trees: a website hides the living, and an export can leave them out."""
    found, waiting = [], [root]
    for pid in waiting:
        if pid in pairs:
            found.append(pid)
        else:
            waiting += [p for p in file.kin[pid]["parents"] if p not in waiting]
    return found


# --------------------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------------------

def _some(side: Side, ids: list[str]) -> str:
    """A few examples. People who may be living are only counted."""
    dead = [pid for pid in ids if pid not in side.facts.living]
    rest, living = len(dead) - SHOWN, len(ids) - len(dead)
    more = [", ".join(f"{pid} {side.name(pid)}" for pid in dead[:SHOWN]), f"{rest:,} more" if rest > 0 else "", f"{living:,} who may be living" if living else ""]
    return " and ".join(filter(None, more))


def _in_words(kind: str, way: str) -> str:
    return WAYS[way].format(day=OTHER_DAY.get(kind, ""))


def _ways(kind: str, rows: list[dict[str, str]]) -> str:
    """ (contradicts the file: 3, missing in the export: 40)"""
    number = Counter(row["way"] for row in rows if "way" in row)
    return f" ({', '.join(f'{_in_words(kind, way)}: {number[way]:,}' for way in WAYS if number[way])})" if number else ""


def _row_line(row: dict[str, str], kind: str, named: bool = False) -> str:
    """One difference. `named`: the list holds several kinds, so the line says which one it is."""
    way = row.get("way", "missing")
    what = f", {_ONE.get(kind, kind)}" if named else ""
    remark = "" if way in ("missing", "only there") else f" ({_in_words(kind, way)})"
    texts = [hio.clean_excerpt(row[side], 120, "") for side in ("file", "export")]
    return f"    {row['id']} {row['name']}{what}{' with ' + row['with'] if 'with' in row else ''}: {texts[0]} in the file, {texts[1]} in the export{remark}{'. ' + row['remark'] if 'remark' in row else ''}"


_ONE = {"partners": "husband or wife", "sex": "male or female"}
_FIRST = {"parents": ("child of other parents", "children of other parents"), "partners": ("other husband or wife", "other husbands and wives"),
          "name": ("person of another name", "people of another name"), "sex": ("person of the other sex", "people of the other sex"), "date": ("date", "dates")}


def _first_lines(rows: list[dict[str, str]]) -> Iterator[str]:
    """What cannot stay as it is, or says more than the file does."""
    number = Counter(row["kind"] if row["kind"] in _FIRST else "date" for row in rows)
    yield f"Correct first: {', '.join(hio.count(number[kind], *words) for kind, words in _FIRST.items() if number[kind])}."
    yield from (_row_line(row, row["kind"], named=True) for row in rows[:SHOWN_FIRST])
    if len(rows) > SHOWN_FIRST:
        yield f"    and {len(rows) - SHOWN_FIRST:,} more. The same command with --json lists them all."
    if number["parents"]:
        yield "Begin with the parents: with a wrong parent the whole line above is wrong."
    yield "Look at the record behind your own tree before you change the website. Sometimes the website is right."


def _living_lines(file: Side, ids: list[str]) -> Iterator[str]:
    if ids:
        yield f"{hio.count(len(ids), 'person has', 'people have')} no date of birth or death. A website can take them for living and hide them, so look at each one there: {_some(file, ids)}."
    if number := len(file.facts.living):
        yield f"{hio.count(number, 'person', 'people')} in this file may really be living. They do not belong in a public file. Check it: archivist before publish --file FILE --to SITE"


def format_plan(path: Path, file: Side) -> str:
    return "\n".join([
        f"What a website must show after the upload of {path}:", *(f"- {name}: {number:,}" for name, number in (file.counts() | {"sources": len(file.tree.sources)}).items()), *_living_lines(file, file.without_dates()),
        "Next: export the tree from the website, then run: archivist readback FILE EXPORT",
        "No export? Compare the website's own lists, for example all births or all weddings on one page. Write down the site, what you compared, and the number.",
    ])


def format_result(report: dict[str, Any], paths: tuple[Path, Path], file: Side, export: Side) -> str:
    width = max(map(len, report["file"]))
    root = report.get("root", "")
    only = f" Only {root} {file.name(root)} and the ancestors, the nearest first." if root else ""
    lines = [f"{paths[0]} was compared with {paths[1]}.{only}", f"{'':{width}}  {'file':>9}  {'export':>9}"]
    lines += [f"{name:{width}}  {number:>9,}  {report['export'][name]:>9,}{'' if number == report['export'][name] else '  <-'}" for name, number in report["file"].items()]
    first, rest = report["correct_first"], {kind: [row for row in rows if row.get("way") not in WRONG] for kind, rows in report["differences"].items()}
    lines += _first_lines(first) if first else ()
    left = [f"- {hio.count(len(ids), 'person', 'people')} {words}: {_some(side, ids)}" for key, side, words in (
        ("only_in_the_file", file, "only in the file"), ("only_in_the_export", export, "only in the export"), ("hidden_in_the_export", file, "hidden in the export as living or private")) if (ids := report[key])]
    for kind, rows in rest.items():
        left += [f"- {KINDS[kind]}: {len(rows):,} {'differs' if len(rows) == 1 else 'differ'}{_ways(kind, rows)}"] if rows else []
        left += [_row_line(row, kind) for row in rows[:SHOWN]]
        if len(rows) > SHOWN:
            left.append(f"    and {len(rows) - SHOWN:,} more. The same command with --json lists them all.")
    lines += ["After that, what is missing or differs in another way:"] * bool(first and left) + left
    if not differs(report):
        everybody = "The one person was" if report["matched"] == 1 else f"All {report['matched']:,} people were"
        lines.append(f"Nothing differs. {everybody} found on both sides.")
    elif first or left:
        lines.append("Correct the file or the website, or write down why the difference is right. Then compare again.")
    else:
        lines.append("The people agree. The numbers marked with <- do not: find out why.")
    if number := report["living_left_out"]:
        lines.append(f"{hio.count(number, 'person', 'people')} who may be living {'is' if number == 1 else 'are'} hidden in the export or not in it. That is right.")
    lines += _living_lines(file, report["look_at_on_the_website"])
    lines.append("An export does not say who appears as living, or which pictures and links are missing. The result holds for this website only.")
    return "\n".join(lines)


def differs(report: dict[str, Any]) -> bool:
    return report["file"] != report["export"] or any(report[key] for key in ("differences", "only_in_the_file", "only_in_the_export", "hidden_in_the_export"))


def _load(path: Path) -> Side:
    if path.is_dir():
        raise ValueError(f"{NOTHING} {path} is a folder. Give a GEDCOM file.")
    try:
        tree = gm.load_tree(path)
    except OSError as exc:
        raise ValueError(f"{NOTHING} {hio.reason_of(exc)}") from exc
    if not tree.people:
        raise ValueError(f"{NOTHING} {path} holds no people. Is it a GEDCOM file? If the website gave you a ZIP file, unpack it first.")
    return Side(tr.Facts(tree, gm.day_of(dt.date.today())))


def run(file_path: Path, export_path: Path | None = None, root: str = "") -> tuple[dict[str, Any], Side, Side | None]:
    """The answer and the trees. For one file: what a website must show. For two: what differs."""
    file = _load(file_path)
    if export_path is None:
        if root:
            raise ValueError(f"{NOTHING} --root compares two trees. Give the tree that you exported from the website as well.")
        return {"must_show": file.counts() | {"sources": len(file.tree.sources)}, "look_at_on_the_website": file.without_dates(), "may_be_living": sorted(file.facts.living)}, file, None
    export = _load(export_path)
    report = compare(file, export, root)
    if not report["matched"]:
        raise ValueError(f"{NOTHING} Nobody in {export_path} has the name and dates of anybody in {file_path}. Are these two copies of one tree?")
    return report, file, export


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    p = hio.Parser(prog="archivist readback", description="After an upload: what the website must show, and what differs in the tree that you exported from it.")
    p.add_argument("file", type=Path, metavar="FILE", help="The GEDCOM file that you uploaded, or the old edition.")
    p.add_argument("export", type=Path, nargs="?", metavar="EXPORT", help="The tree that you exported from the website after the upload, or the new edition.")
    p.add_argument("--root", default="", metavar="PERSON", help="Compare only this person of FILE and the ancestors. A record number such as @I1@, or a full name. Needs EXPORT.")
    p.add_argument("--json", action="store_true", help="Print JSON, with every difference.")
    args = p.parse_args(argv)
    report, file, export = run(args.file, args.export, args.root)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_result(report, (args.file, args.export), file, export) if export else format_plan(args.file, file))
    return 1 if export and differs(report) else 0


if __name__ == "__main__":
    raise SystemExit(main())
