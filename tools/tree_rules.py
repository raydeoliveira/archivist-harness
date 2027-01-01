#!/usr/bin/env python3
"""The tests behind `archivist tree-check`. Each one found real errors in a real family tree.

Every test is a generator that takes a `Facts` view of the tree and yields `Finding`s. The table
`TESTS` at the end gives the name, the reason and the way to settle each test.

Levels:
- error:  the facts cannot all be true, or are very unlikely. Something in the file is probably wrong.
- review: two records or two facts need a comparison by eye.
- advice: often right. Worth a look when you work on this family anyway.
A date with ABT, EST, CAL or INT, or on hold (`2 _DISPUTED_DATE`), never gives more than `review`.
Within a level the score follows `MEASURED` and `JUDGED`: how often such a finding was right in a real tree.
Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field, replace
from functools import cached_property
from itertools import combinations, permutations
from pathlib import Path
import re
import sys
from typing import Callable, Collection, Iterable, Iterator
import unicodedata

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import living_names as ln  # noqa: E402
import named_relatives as nr  # noqa: E402
import text_facts as tf  # noqa: E402
import vault_lookup as vl  # noqa: E402

YOUNGEST = {"mother": 16, "father": 16}
YOUNGEST_CERTAIN = {"mother": 13, "father": 14}
OLDEST = {"mother": 50, "father": 70}
OLDEST_CERTAIN = {"mother": 52, "father": 80}
POSTHUMOUS_DAYS = 300
BURIED_WITHIN = 31  # days after the death, where only the burial is known
COUPLE_CERTAIN = 80  # years between the births of husband and wife. The widest known couple was 76 years apart
FULL_TERM_DAYS = 270
SHORTEST_BIRTH_GAP_DAYS = 210
LONGEST_BIRTH_SPAN = 27
LONGEST_BIRTH_SPAN_CERTAIN = 39  # from 13 to 52
LATEST_BIRTH_AFTER_WEDDING = 30
YOUNGEST_MARRIAGE = 12
YOUNGEST_GENERATION = 16
LONGEST_GENERATION = 45
KIN_STEPS = 4
LAST_DISPENSATIONS = 1917
LATE_BAPTISM_DAYS = 60
WEDDINGS_APART = 400  # days between two weddings of one person. In one real tree the shortest time was 532
COPIED_BAPTISMS, WAITED_LONGER = 5, 10  # so many with both on one day, and so many who waited more than a day, before the file says anything about copies
LOOSE_LIMIT_DAYS = 731  # a year that was rounded outward must not come back as too loose
GROWN_UP = 12
LONGEST_LIFE = 105
LIVING_YEARS = 110

# Events that need a living person. Probate, wills and later ordinances may follow the burial.
_LIFE_EVENTS = {
    "BIRT": "birth", "BAPM": "baptism", "CHR": "baptism", "RESI": "residence", "CENS": "census", "OCCU": "occupation",
    "EDUC": "school", "GRAD": "graduation", "IMMI": "immigration", "EMIG": "emigration", "NATU": "naturalisation",
    "CONF": "confirmation", "FCOM": "first communion", "ORDN": "ordination", "RETI": "retirement",
}
_BORN = re.compile(r"\b(?:born|birth|nasc\w*|nacid\w*|nacio|nacimiento|nee?s?|naissance|nat[oaiu]s?|nacque|nascita|geboren\w*|geburt\w*)\b", re.IGNORECASE)
_BAPTIZED = re.compile(r"\b(?:bap?ti[sz]\w*|bauti[sz]\w*|bapteme|christen\w*|battezz\w*|battesimo|getauft|taufe)\b", re.IGNORECASE)
_SAME_DAY = re.compile(  # in the languages of the books: the same day, on the day of birth, born today
    r"\bsame day\b(?! as\b)|\bon the (?:very )?day (?:of (?:his |her |its |the )?birth|(?:when |that )?(?:s?he|it) was born)\b|\bborn (?:today|th(?:is|at) day)\b"
    r"|\b(?:mesmo|dito|proprio) dia\b(?! (?:que|de outr))|\bno dia (?:do nascimento|em que nasceu)\b|\bnasc(?:id[oa]|eu) hoje\b"
    r"|\bmeme jour\b(?! que)|\bjour meme\b|\bjour de (?:sa|la) naissance\b|\bnee? (?:ce jour|aujourd.?hui)\b"
    r"|\bmismo dia\b(?! que)|\bdia de su nacimiento\b|\b(?:nacid[oa]|nacio) hoy\b|\b(?:stesso|medesimo) giorno\b|\bnat[oa] oggi\b"
    r"|\b(?:selben|gleichen|demselben) tage?\b|\bheute geboren\b|\beodem die\b|\bhodie nat|\bnat(?:us|a) hodie\b", re.IGNORECASE)
_BOTH_ON = re.compile(  # "born and baptized on 1 June 1726": one date for the two
    r"\bborn and (?:was )?(?:bapti[sz]ed|christened) (?:on )?(?:the )?\d|\bnasc\w+ e (?:foi )?bap?ti[sz]ad[oa]s? (?:em |a |aos? |no dia |aos dias? )?\d"
    r"|\bnee? et baptisee? le \d|\bnaci\w* y (?:fue )?bauti[sz]ad[oa] (?:el )?\d|\bnat[oa] e battezzat[oa] il \d|\bgeboren und getauft am \d", re.IGNORECASE)
_NO_PROOF = re.compile(  # a denial, a guess, somebody else, or a remark about a file instead of the act
    r"\b(?:not|never|neither|wrong\w*|false|errors?|mistake\w*|perhaps|maybe|probabl[ey]|possibly|presum\w+|assum\w+|unless|nao|nunca|nem|errad\w*|engan\w*|talvez|provavel\w*|pas|jamais|peut|nicht|kein\w*|falsch|vielleicht"
    r"|brothers?|sisters?|cousins?|godparents?|godfather|godmother|irmas?|irmaos?|primos?|primas?|padrinhos?|madrinhas?|freres?|soeurs?|trees?|arvores?|files?|ficheiro|websites?|sites?|ancestry|myheritage|familysearch|geneanet|cop(?:y|ied|ies)|copiad\w*|imported|index)\b"
    r"|n['’]t\b|\bno (?:nacio|fue|es|era|se)\b", re.IGNORECASE)
_COPYING = re.compile(  # how somebody filled the two fields, or only a question
    r"\btaken (?:from|as|for)\b|\bentered (?:with|as|by|from|under)\b|\b(?:derived|calculated|filled|typed|index\w*|indice|copyists?)\b|\b(?:guess|estimat|estimad|deduzid|calculad|preenchid|inserid)\w*"
    r"|\b(?:re)?tirad[oa]s? d|\bsacad[oa]s? d|\btomad[oa]s? d|\b(?:calculee|estimee|abgeleitet|geschatzt|ubernommen|stimat[oa]|ricavat[oa])\b|\?", re.IGNORECASE)
_SOMEBODY_ELSE = re.compile(  # "her daughter", "filha Ana", or a sentence that begins with "Her husband". "Daughter of Ana" is the person
    r"\b(?:his|her|their|suas?|seus?|sus?|sa|ses|suoi?|sue|seine?|ihre?) (?:\w+ ){0,2}?(?:sons?|daughters?|child(?:ren)?|grandsons?|granddaughters?|filh[oa]s?|net[oa]s?|hij[oa]s?|niet[oa]s?|fils|filles?|enfants?"
    r"|figli[oae]?|sohn|tochter|kind(?:er)?)\b|\bson (?:fils|enfant)\b|\b(?:son|daughter|filh[oa]|hij[oa]|fils|fille|figli[oa]|sohn|tochter) (?-i:[A-Z])"
    r"|^\W*(?:(?:the|o|a|el|la|le|il) )?(?:(?:his|her|their|sua?|seu|sa|son|suo|seine?|ihre?) )?(?:\w+ )?(?:husband|wife|mother|father|parents|marido|mulher|esposa|mae|pai|pais|mujer|madre|padres?|mari|femme|mere|pere"
    r"|marito|moglie|mann|frau|mutter|vater)\b(?! of\b)", re.IGNORECASE)
_LINK = r"(?:\W+(?:here|there|aqui|as|an?|when|while|being|already|at|the|of|in|he|she|was|ja|em|de|na|no|quando|sendo|como|idade|era|siendo|ya|cuando|edad|l|comme|en|da|eta|im|aged?|aos|com|los|con|mit|von|alter|ans?)){0,5}"
_GROWN_UP = re.compile(  # "baptized as an adult", "an adult slave, baptized here", "baptismo de adulto"
    rf"{_BAPTIZED.pattern}{_LINK}\W+adult|\badult\w*(?:\W+(?:slave|servant|convert|jew|moor|muslim|man|woman|person|who|was|and|when|foi|que|e|escrav[oa]|serv[oa]|homem|mulher|indi[oa]|pret[oa]|pard[oa]|negr[oa]|mour[oa]"
    rf"|fue|y|esclav[oa]|hombre|mujer|et|ete|esclave|homme|femme)){{0,3}}\W+{_BAPTIZED.pattern}|\berwachsene\w* getauft|\berwachsenentaufe"
    r"|\bcatech?umen\w*|\b(?:an?|the|new|um|uma|un|una) converti?d?[oas]?\b.{0,40}\b(?:adult|\d+ (?:years|anos))", re.IGNORECASE)
_AGE_THEN = re.compile(rf"{_BAPTIZED.pattern}{_LINK}\W+(\d+) (?:years? old|years? of age|anos|ans|jahren?|anni)\b|{_BAPTIZED.pattern}(?:\W+(?:here|there|at|the)){{0,3}}\W+aged? (?:of )?(\d+)\b(?! (?:days?|weeks?|months?))", re.IGNORECASE)
_TWIN_WORDS = re.compile(r"\b(?:twins?|triplets?|g[eéê]me[oa]s?|geminad[oa]s?|mellizos?|jumeaux|jumelles)\b", re.IGNORECASE)


@dataclass(slots=True)
class Finding:
    """One probable error.

    `basis` holds the values it rests on, so a changed value makes a new finding.
    `others` are more people on whose dates it rests: the wife in a wedding, or relatives for whom the same dates do not fit either.
    `compared` are people of whom it says that something is equal or close together: a name, a day, a few weeks.
    """

    test: str
    level: str
    score: int
    people: list[str]
    families: list[str]
    message: str
    basis: list[str] = field(default_factory=list)
    others: list[str] = field(default_factory=list)
    compared: list[str] = field(default_factory=list)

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

    @property
    def closed(self) -> bool:
        return self.low > gm.OPEN_LOW and self.high < gm.OPEN_HIGH


def _window(value: gm.DateValue, label: str, *, back: int = 0, held: bool = False) -> Window:
    """`back` widens the start for a stand-in date: a birth lies some time before the baptism."""
    sure = not value.approx and not held and value.low <= value.high
    low = max(gm.OPEN_LOW, value.low - back)
    return Window(low, value.high, sure and not back, sure, f"{label} {value.raw}{', a date on hold' if held else ''}", held)


def _begin_or_end(person: gm.Person, own: tuple, label: str, stand_in: tuple, other_label: str, back: int) -> Window | None:
    """The own event, or else the stand-in. "Born before 6 June" is open on one side. The baptism of 5 June closes it, and no check gets weaker."""
    value, other = person.date(*own), person.date(*stand_in)
    if value and other and not value.closed and other.closed:
        low, high = max(value.low, other.low - back), min(value.high, other.high)
        if low <= high:
            return Window(low, high, low == value.low, high == value.high or not other.approx, f"{other_label} {other.raw}")
    if value:
        return _window(value, label)
    if other:
        return _window(other, other_label, back=back)
    held = person.held(*own)
    return _window(held, label, held=True) if held else None


def _born_and_baptized_on(text: str) -> list[frozenset[tf.Day]]:
    """The days that stand in each sentence about a birth and a baptism on one day, if nothing in it speaks against that."""
    return [
        tf.exact_days(sentence) for sentence in _sentences(text)
        if (_SAME_DAY.search(sentence) and _BORN.search(sentence) and _BAPTIZED.search(sentence) or _BOTH_ON.search(sentence)) and not _doubtful(sentence)
    ]


def _doubtful(sentence: str) -> bool:
    """The sentence denies, guesses, asks, or speaks of somebody else or of a file."""
    return any(words.search(sentence) for words in (_NO_PROOF, _COPYING, _SOMEBODY_ELSE))


def _says_adult(sentence: str) -> bool:
    """The baptism itself was that of an adult. "Baptized here and died as an adult" says nothing of the kind."""
    ages = [int(number) for match in _AGE_THEN.finditer(sentence) for number in match.groups() if number]
    return bool(_GROWN_UP.search(sentence) or any(age > 1 for age in ages)) and not _doubtful(sentence)


def _sentences(text: str) -> list[str]:
    """A question keeps its mark."""
    return re.findall(r"[^.;!?\n]+\??", gm.strip_accents(text))


def listed(parts: Iterable[str]) -> str:
    """"A, B and C"."""
    *most, last = [*parts] or [""]
    return f"{', '.join(most)} and {last}" if most else last


def _after(day: int, years: int) -> int:
    """So many years later, or earlier with a minus. To the day it does not matter here, and with open dates it works as well."""
    return day + int(years * gm.YEAR)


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
        self.same_day_elsewhere: set[str] = set()  # people of a public copy of whom the private tree says that they were born and baptized on one day
        self._same_day: dict[str, list[frozenset[tf.Day]]] = {}
        self._grown_up: dict[str, bool] = {}
        self._names: dict[str, str] = {}
        self.unnamed: set[str] = set()  # people with the name of somebody who may be living, when the answer says that the two names are the same
        self._born: dict[str, Window | None] = {}
        self._died: dict[str, Window | None] = {}

    @cached_property
    def living(self) -> dict[str, str]:
        return possibly_living(self)

    @cached_property
    def first_living_day(self) -> int:
        """Whoever was born before this day is dead by now."""
        return _after(self.today, -LIVING_YEARS)

    @cached_property
    def births(self) -> _Births:
        """The latest day on which each person can have been born, and what was not believed for that."""
        return latest_births(self)

    def unknown_may_be_living(self, pid: str, role: str) -> bool:
        """Can somebody whom this tree does not have, a relative of this person, have been born less than 110 years ago? `role`: a key of YEARS_LATER."""
        return _after(self.births.latest[pid], YEARS_LATER[role]) > self.first_living_day

    @cached_property
    def living_names(self) -> ln.LivingNames:
        def long_ago(person: gm.Person) -> bool:
            return shown_dead(person, self.today) or (born := person.born_or_baptized()) is not None and born.high < self.first_living_day

        also = [person for person in self.tree.repeated if not long_ago(person)]
        return ln.LivingNames(self.tree, self.living, gm.year_of(self.first_living_day), gm.year_of(self.today), also)

    def quote(self, text: str, width: int = 0) -> str:
        """The words of a note for an answer. Answers get shared, so words that name somebody who may be living stay in the tree."""
        if self.living_names.people(getattr(text, "whole", text)):
            return "(these words may name somebody who is living. Read them in the tree)"
        return f'"{hio.clean_excerpt(text, width, "") if width else text}"'

    def name(self, pid: str) -> str:
        """The name of a person for an answer. Empty for somebody who may be living. Of "Rosa /Papoila/ mother of Lia Ventoinha" only Rosa Papoila is left."""
        if pid not in self._names:
            written = self.tree.people[pid].names[:1] if pid not in self.living else []
            forms = [form for raw in written for form in (gm.clean_name(raw), gm.clean_name("{} /{}/".format(*gm.name_parts(raw))))]
            self._names[pid] = next((form for form in forms if not self.living_names.people(form)), "")
        return "" if pid in self.unnamed else self._names[pid]

    @cached_property
    def own_dates(self) -> dict[str, _OwnDates]:
        """What the own dates of each person say about the birth."""
        return {pid: _own_dates(self, person) for pid, person in self.tree.people.items()}

    @cached_property
    def birth_steps(self) -> tuple[dict[str, _Born], _Steps, _Steps]:
        """Between which days each person was born, by the own dates, and what `_steps` says about the closest relatives."""
        own = {pid: _born_by_own_dates(self, person) for pid, person in self.tree.people.items()}
        return own, *_steps(self, own)

    @cached_property
    def birth_limits(self) -> dict[str, tuple[int, int]]:
        """The same with the dates of parents, children, husbands and wives. People who may be living show nothing."""
        return _birth_limits(*self.birth_steps)

    @cached_property
    def one_day(self) -> list[tuple[str, str, str]]:
        """(event, a, b) for two people of one name who share an exact day of birth, baptism, death or burial."""
        return list(_one_name_one_day(self))

    def born(self, pid: str) -> Window | None:
        """Birth, or else the baptism as its latest day, or else a birth date on hold."""
        if pid not in self._born:
            person = self.tree.people[pid]
            back = gm.OPEN_HIGH if self.baptized_grown_up(person) else 366
            self._born[pid] = _begin_or_end(person, ("BIRT",), "born", ("BAPM", "CHR"), "baptized", back)
        return self._born[pid]

    def baptized_grown_up(self, person: gm.Person) -> bool:
        """A convert, for example. The record has to say so: by an age at the baptism, or in a note. Then the baptism says nothing about the year of birth."""
        if person.id not in self._grown_up:
            ages = (int(number) for event in person.events if event.tag in ("BAPM", "CHR") for number in re.findall(r"(\d+) ?Y", event.age.upper()))
            self._grown_up[person.id] = person.date("BAPM", "CHR") is not None and (
                any(age > 1 for age in ages) or any(_says_adult(sentence) for text in person.texts for sentence in _sentences(text)))
        return self._grown_up[person.id]

    def says_born_that_day(self, person: gm.Person, sources: Iterable[str] | None = None) -> bool:
        """A note or a cited source says that the child was born and baptized on one day.

        A whole book as a source says it about one child, and many people cite it. So a source counts only when it is about one day.
        A sentence that names other days than the birthday is about somebody else.
        """
        cited = [s for s in (person.sources if sources is None else sources) if s not in self._whole_books]
        said = [days for text in person.texts for days in _born_and_baptized_on(text)] + [days for source in cited for days in self._said_in(source)]
        birth = person.date("BIRT")
        own = {birth.ymd, (0, *birth.ymd[1:])} if birth and birth.ymd else set()
        return person.id in self.same_day_elsewhere or any(not days or not own or days & own for days in said)

    def _said_in(self, source: str) -> list[frozenset[tf.Day]]:
        if source not in self._same_day:
            self._same_day[source] = _born_and_baptized_on(self.tree.sources.get(source, ""))
        return self._same_day[source]

    @cached_property
    def _whole_books(self) -> set[str]:
        """Sources of several people who have birth and baptism on one day, but not all on the same one."""
        days: dict[str, set[int]] = {}
        for person in self.tree.people.values():
            birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
            if birth and baptism and birth.ymd and birth.low == baptism.low:
                for source in person.sources:
                    days.setdefault(source, set()).add(birth.low)
        return {source for source, found in days.items() if len(found) > 1}

    def died(self, pid: str) -> Window | None:
        """Death, or else the burial as its latest day, or else a death date on hold."""
        if pid not in self._died:
            self._died[pid] = _begin_or_end(self.tree.people[pid], ("DEAT",), "died", ("BURI", "CREM"), "buried", BURIED_WITHIN)
        return self._died[pid]

    def when(self, pid: str, text: str) -> str:
        """A date for a message. Dates of people who may be living stay out of every report."""
        return "date hidden" if pid in self.living else text

    def wedding(self, family: gm.Family) -> str:
        """The wedding date for a message, hidden when one of the couple may be living."""
        value = family.date("MARR")
        return "no wedding date" if not value else "date hidden" if any(p in self.living for p in family.spouses) else value.raw

    def show(self, *ids: str, alike: Iterable[str] = ()) -> str:
        """IDs with names. A person who may be living is shown by ID only, because reports get shared.

        `alike`: people who have one name, as the message says. When one of them may be living, the name of the others would give it away.
        """
        parts = []
        hidden = any(pid in self.living for pid in alike)
        for pid in ids:
            person = self.tree.people.get(pid)
            name = "(possibly living)" if pid in self.living else "" if person is None or hidden else self.name(pid) if person.names else "(no name)"
            parts.append(f"{pid} {name}".rstrip())
        return listed(parts)

    def day(self, people: Iterable[str], text: str) -> str:
        """A date that several people share, hidden when one of them may be living."""
        return "date hidden" if any(pid in self.living for pid in people) else text

    def distance(self, people: Iterable[str], text: str, vague: str) -> str:
        """The time between two dates. Beside the date of a dead person it would give away the hidden date of a living one."""
        return vague if any(pid in self.living for pid in people) else text

    def parent_pairs(self) -> Iterator[tuple[gm.Family, str, str, list[str]]]:
        """(family, parent, 'mother' or 'father', children) for every parent with children by birth."""
        for family in self.tree.families.values():
            children = self.tree.natural_children(family)
            if children:
                for pid, role in self.tree.parents_in(family):
                    yield family, pid, role, [c for c in children if c != pid]


COMPARE = "compare-with-living"


def for_a_report(facts: Facts, finding: Finding) -> Finding:
    """The finding itself, or only which records to compare, when it would give a living person away.

    "@A@ and @B@ (possibly living) have the same birth date (date hidden)" looks safe. But another line may name the birthday of @A@.
    """
    if {pid in facts.living for pid in finding.compared} != {True, False}:
        return finding
    people = sorted(set(finding.compared))
    return Finding(COMPARE, "review", 50, people, [], f"Compare {listed(pid + ' (possibly living)' * (pid in facts.living) for pid in people)}.")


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


def _few(number: int) -> str:
    return "Nobody was" if number == 0 else "Only one was" if number == 1 else f"Only {number} were"


def birth_baptism(facts: Facts) -> Iterator[Finding]:
    """Same day and month in another year, or the same date twice.

    The file itself shows whether children were baptized at once. Where that was the custom, many were also baptized the day after, and few later.
    Where others waited longer and the day after is rare, a heap on the first day is probably a heap of copies.
    People who may be living are not counted: the numbers stand in the message.
    """
    pairs = [(p, b, c) for p in facts.tree.people.values() if (b := p.date("BIRT")) and b.ymd and (c := p.date("BAPM", "CHR")) and c.ymd]
    proved = {p.id for p, b, c in pairs if (b.low == c.low or b.ymd == c.ymd) and facts.says_born_that_day(p)}
    waited = [0 if b.ymd == c.ymd else c.low - b.low for p, b, c in pairs if p.id not in proved and p.id not in facts.living]
    same_day, next_day, later = waited.count(0), waited.count(1), sum(1 < days <= LATE_BAPTISM_DAYS for days in waited)
    copied = same_day >= COPIED_BAPTISMS and later >= WAITED_LONGER and later > 2 * next_day and same_day > 2 * next_day + 3
    for person, birth, baptism in pairs:
        if birth.ymd[1:] != baptism.ymd[1:] and birth.low != baptism.low:
            continue
        gap = abs(baptism.ymd[0] - birth.ymd[0]) if birth.low != baptism.low else 0  # one day can have two dates, in the old and in the new calendar
        dates = [birth.raw, baptism.raw]
        born, baptized = (facts.when(person.id, d) for d in dates)
        if gap:
            if facts.baptized_grown_up(person):
                continue  # on the birthday, as some churches do it
            yield Finding(
                "birth-baptism-year", "review", 60, [person.id], [],
                f"{facts.show(person.id)}: birth ({born}) and baptism ({baptized}) have the same day and month, "
                f"{gap} year{'s' if gap != 1 else ''} apart. One year is probably a slip.", dates,
            )
        else:
            doubtful = copied and person.id not in proved
            others = same_day - (person.id not in facts.living)
            more = (f", like {hio.count(others, 'other person', 'other people')} in this file. {_few(next_day)} baptized the day after birth, but {later} later, so many of these birthdays may be copies of the baptism"
                    if doubtful else ". A note says that it was the same day" if person.id in proved else "")
            yield Finding(
                "birth-is-baptism", "review" if doubtful else "advice", 45 if doubtful else 20, [person.id], [],
                f"{facts.show(person.id)}: birth and baptism have the same date ({born}){more}.", dates,
            )


def _no_baby(birth: gm.DateValue | None, baptism: gm.DateValue | None) -> bool:
    """Even the last possible day of birth lies more than a year before the baptism. One of the two dates is wrong, or somebody else's, unless an adult was baptized."""
    return bool(birth and baptism and birth.high + 366 < baptism.low)


def late_baptism(facts: Facts) -> Iterator[Finding]:
    """Before 1850 a child was baptized within days or a few weeks. A date such as "BEF 1700" can show it too: with a baptism of 1730 the two don't fit."""
    for person in facts.tree.people.values():
        birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
        if not (birth and baptism) or birth.high >= gm.day_number(1850, 1, 1) or _same_anniversary(birth, baptism):
            continue
        days, exact = baptism.low - birth.high, birth.ymd and baptism.ymd
        if _no_baby(birth, baptism):
            if facts.baptized_grown_up(person):
                continue
            wait = f"at least {hio.count(int(days / gm.YEAR), 'year')} after the birth"
        elif exact and days > LATE_BAPTISM_DAYS:
            wait = f"{days} days after the birth"
        else:
            continue
        yield Finding(
            "late-baptism", "review", 52, [person.id], [],
            f"{facts.show(person.id)} was baptized {facts.distance([person.id], wait, 'long after the birth')}: {facts.when(person.id, f'{birth.raw} and {baptism.raw}')}.",
            [birth.raw, baptism.raw],
        )


def died_as_child(facts: Facts) -> Iterator[Finding]:
    """Somebody who died that young has no wife, husband or children."""
    for pid, families in facts.marriages.items():
        born, died = facts.born(pid), facts.died(pid)
        years = gm.years_between(born.low, died.high) if born and died else -1
        if 0 <= years < GROWN_UP or years >= 0 and died.high < gm.OPEN_HIGH and born.low > _born_by_then(facts, pid, died.high)[0]:
            yield Finding(
                "died-as-child", _level(born.low_sure and died.high_sure), 86, [pid], [f.id for f in families],
                f"{facts.show(pid)} died {facts.distance([pid], f'before the age of {max(GROWN_UP, int(years) + 1)}', 'as a child')} ({facts.when(pid, f'{born.text}, {died.text}')}), "
                f"but stands as a husband, wife or parent.", [born.text, died.text],
            )


def _born_by_then(facts: Facts, pid: str, gone: int) -> tuple[int, str, str]:
    """(the last possible birth, "as a father", family) of somebody who was dead by the day `gone` and had a husband, a wife or a child. A father can have died before the birth."""
    last, person = (gm.OPEN_HIGH, "", ""), facts.tree.people[pid]
    for family in facts.marriages[pid]:
        role = dict(facts.tree.parents_in(family))[pid]
        if any(cid != pid for cid in facts.tree.natural_children(family)):
            last = min(last, (gm.years_earlier(gone + (POSTHUMOUS_DAYS if role == "father" else 0), YOUNGEST_CERTAIN[role]), f"as a {role}", family.id))
        if any(other != pid and other in facts.tree.people for other in family.spouses):
            last = min(last, (gm.years_earlier(gone, _youngest_at_wedding(person)), "as a husband" if role == "father" else "as a wife", family.id))
    return last


def _youngest_at_wedding(person: gm.Person) -> int:
    return 14 if person.sex == "M" else 12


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
    couple: tuple[str, ...] = ()


def event_order(facts: Facts) -> Iterator[Finding]:
    """Baptism before birth, burial before death, or life events outside the life."""
    for person in facts.tree.people.values():
        clashes = list(_order_clashes(facts, person))
        if clashes:
            sure = any(c.sure and not c.value.approx and not c.other.approx for c in clashes)
            text = "; ".join(
                f"{c.what} ({facts.day((person.id, *c.couple), c.value.raw)}) stands {c.how} ({facts.when(person.id, c.other.raw)})" for c in clashes
            )
            yield Finding(
                "event-order", _level(sure), 90, [person.id], [], f"{facts.show(person.id)}: {text}.",
                [f"{c.what} {c.value.raw}" for c in clashes], [pid for c in clashes for pid in c.couple],
            )


def _order_clashes(facts: Facts, person: gm.Person) -> Iterator[_Clash]:
    birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
    death, burial, probate = person.date("DEAT"), person.date("BURI", "CREM"), person.date("PROB")
    by_baptism = baptism and not (birth and birth.closed) and not facts.baptized_grown_up(person)
    if birth and baptism and _before(baptism, birth) and not _same_anniversary(birth, baptism):
        yield _Clash("baptism", baptism, "before the birth", birth)
    if death and burial and _before(burial, death):
        yield _Clash("burial", burial, "before the death", death)
    elif death and burial and death.ymd and burial.ymd and burial.low - death.high > 60:
        days = facts.distance([person.id], f"{burial.low - death.high} days", "long")
        yield _Clash("burial", burial, f"{days} after the death", death, sure=False)
    if death and probate and _before(probate, death):
        yield _Clash("probate", probate, "before the death", death)
    start = ("baptism", baptism) if by_baptism else ("birth", birth)
    ends = [("death", death), ("burial", burial), ("probate", probate)]
    end = next((one for one in ends if one[1] and one[1].high < gm.OPEN_HIGH), next((one for one in ends if one[1]), ends[0]))
    if start[1] and end[1] and _before(end[1], start[1]):
        yield _Clash(end[0], end[1], f"before the {start[0]}", start[1])
    else:
        yield from _outside_life(facts, person, start, end)


def _life_events(facts: Facts, person: gm.Person) -> list[tuple[str, gm.DateValue, tuple[str, ...]]]:
    """Dated events that need a living person, with the weddings and the couple of each."""
    events = [(_LIFE_EVENTS[e.tag], e.date, ()) for e in person.events if e.tag in _LIFE_EVENTS and e.date and e.date.known]
    events += [("marriage", value, tuple(f.spouses)) for f in facts.marriages[person.id] if (value := f.date("MARR"))]
    return list(dict.fromkeys(events))


def _outside_life(facts: Facts, person: gm.Person, start: tuple, end: tuple) -> Iterator[_Clash]:
    for what, value, couple in _life_events(facts, person):
        if end[1] and _before(end[1], value):
            yield _Clash(what, value, f"after the {end[0]}", end[1], couple=couple)
        elif start[1] and what not in ("birth", "baptism") and _before(value, start[1]):
            yield _Clash(what, value, f"before the {start[0]}", start[1], couple=couple)


def lifespan(facts: Facts) -> Iterator[Finding]:
    """From the birth to the death. Where one of them is missing or vague, such as "born before 1781", the first or the last event that needs a living person can say more."""
    for pid, person in facts.tree.people.items():
        born, last, first_couple, last_couple, young = facts.born(pid), facts.died(pid), (), (), 0
        events = _life_events(facts, person)
        if events and not (born and born.closed and born.high_sure):
            grown = {"marriage": 14 if person.sex == "M" else 12}  # the age at the wedding, at the least
            what, value, couple = min(events, key=lambda event: event[1].high - grown.get(event[0], 0) * gm.YEAR)
            if not born or value.high - grown.get(what, 0) * gm.YEAR < born.high:
                born, first_couple, young = _window(value, what), couple, grown.get(what, 0)
        if events and not (last and last.closed and last.low_sure):
            what, value, couple = max(events, key=lambda event: event[1].low)
            if not last or value.low > last.low:
                last, last_couple = _window(value, what), couple
        if born and last and LONGEST_LIFE < (years := gm.years_between(born.high, last.low) + young) < 1000:  # more: one end is open
            start, end = (f"{day.text.split()[0]} (date hidden)" if facts.living.keys() & couple else day.text for day, couple in ((born, first_couple), (last, last_couple)))
            couples = [*first_couple, *last_couple]
            yield Finding(
                "lifespan", _level(last.low_sure and born.high_sure), min(95, 60 + int(years) - LONGEST_LIFE), [pid], [],
                f"{facts.show(pid)} would have lived {facts.distance((pid, *couples), f'at least {int(years)}', 'too many')} years: {facts.when(pid, f'{start}, {end}')}.",
                [born.text, last.text], couples,
            )


def odd_name(facts: Facts) -> Iterator[Finding]:
    """Empty names, placeholders in the place of a parent, digits, and the same word twice in a row."""
    for person in facts.tree.people.values():
        written = person.name
        words = [w for w in re.findall(r"[^\W\d_]{2,}", gm.strip_accents(written).lower())]
        doubled = next((a for a, b in zip(words, words[1:]) if a == b and a not in gm.PARTICLES), "")
        key, living = person.key, person.id in facts.living
        who = facts.show(person.id) if living else f"{person.id} {facts.quote(written)}"
        if key.nobody and facts.marriages[person.id]:
            says = "has no real name, or all of it stands in quotes or brackets. Is it only an empty place for a parent or spouse? Then leave that place empty" if living else (
                "is not a person, but stands as a parent or spouse. Leave an unknown place empty")
            yield Finding("odd-name", "review", 25, [person.id], [f.id for f in facts.marriages[person.id]], f"{who} {says}.", [written])
        elif not key.words or key.nobody or key.first in gm.UNKNOWN_WORDS and not key.rest:
            yield Finding("odd-name", "advice", 10, [person.id], [], f"{who} has no real name{', or all of it stands in quotes or brackets' if living else ''}.", [written])
        elif doubled:
            word = "a word" if living else f"the word {facts.quote(doubled)}"
            yield Finding("odd-name", "review", 20, [person.id], [], f"{facts.show(person.id)}: the name holds {word} twice in a row.", [written])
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
            most, least = gm.years_between(parent.low, child.high), gm.years_between(parent.high, child.low)
            if most < YOUNGEST[role] and most > -1000:
                sure = child.high_sure and parent.low_sure and most < YOUNGEST_CERTAIN[role]
                age = facts.distance((pid, cid), f"at most {int(most)}" if most >= 0 else "not yet born", "too young")
                found.append((cid, child, age, sure, YOUNGEST[role] - most))
            elif OLDEST[role] < least < 1000:
                sure = child.low_sure and parent.high_sure and least > OLDEST_CERTAIN[role]
                found.append((cid, child, facts.distance((pid, cid), f"at least {int(least)}", "too old"), sure, least - OLDEST[role]))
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
                f"The {role} {facts.show(pid)} ({facts.when(pid, end.text)}) was dead at the birth of {_share([c for c, _ in late], len(dated))}: {details}.",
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
        births = [(w, c) for c in kids if (w := facts.born(c))]
        first = min((b for b in births if b[0].high < gm.OPEN_HIGH), key=lambda b: b[0].high, default=None)  # "before 1650" is enough for the first child
        last = max((b for b in births if b[0].low > gm.OPEN_LOW), key=lambda b: b[0].low, default=None)
        if not first or not last or first[1] == last[1]:
            continue
        span = gm.years_between(first[0].high, last[0].low)
        if span > LONGEST_BIRTH_SPAN:
            sure = first[0].high_sure and last[0].low_sure
            rare = span <= LONGEST_BIRTH_SPAN_CERTAIN
            yield Finding(
                "births-too-far-apart", _level(sure and not rare), 55 if not sure else 70 if rare else 87, [mother, first[1], last[1]],
                list(dict.fromkeys(f.id for c in (first[1], last[1]) for f in facts.homes[c])),
                f"The children of {facts.show(mother)} were born over {facts.distance((first[1], last[1]), f'at least {int(span)}', 'too many')} years: {facts.show(first[1])} "
                f"({facts.when(first[1], first[0].text)}) to {facts.show(last[1])} ({facts.when(last[1], last[0].text)}).{facts.distance((first[1], last[1]), ' That is very rare.' * rare, '')}",
                [first[0].text, last[0].text],
            )


def births_too_close(facts: Facts) -> Iterator[Finding]:
    """Two births to one mother less than nine months apart, except twins."""
    for mother, kids in _by_mother(facts).items():
        dated = []
        for cid in kids:
            person = facts.tree.people[cid]
            birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
            if birth and birth.closed or facts.baptized_grown_up(person):
                baptism = None
            exact = next((value for value in (birth, baptism) if value and value.ymd), None)
            if exact:
                dated.append((exact.low, birth is exact, cid, ("born " if birth is exact else "baptized ") + exact.raw))
        dated.sort()
        for (day_a, sure_a, a, text_a), (day_b, sure_b, b, text_b) in zip(dated, dated[1:]):
            gap = day_b - day_a
            twins = gap <= 2 or (not (sure_a and sure_b) and gap <= 15)
            if twins or gap >= FULL_TERM_DAYS:
                continue
            level = _level(sure_a and sure_b and gap < SHORTEST_BIRTH_GAP_DAYS)
            pair = [(a, text_a), (b, text_b)]
            if a in facts.living or b in facts.living:
                pair.sort()  # the order would say who was born first
            homes = [f.id for f in facts.homes[a] if f in facts.homes[b]] or [f.id for pid, _ in pair for f in facts.homes[pid]]
            yield Finding(
                "births-too-close", level, 85 - gap // 6, [*(pid for pid, _ in pair), mother], list(dict.fromkeys(homes)),
                f"{' and '.join(f'{facts.show(pid)} ({facts.when(pid, text)})' for pid, text in pair)} are {facts.distance((a, b), str(gap), 'too few')} days apart, "
                f"but have one mother, {facts.show(mother)}.",
                [text_a, text_b], compared=[a, b],
            )


def born_before_wedding(facts: Facts) -> Iterator[Finding]:
    for family in facts.tree.families.values():
        wedding = family.date("MARR")
        if not wedding or wedding.approx:
            continue
        children = [(c, w) for c in facts.tree.natural_children(family) if (w := facts.born(c))]
        early = [(c, w) for c, w in children if w.high_sure and 366 < wedding.low - w.high < 10 ** 6]
        if early:
            years = int(gm.years_between(min(w.high for _, w in early), wedding.low))
            details = "; ".join(f"{facts.show(c)} ({facts.when(c, w.text)})" for c, w in early)
            parents = [s for s in family.spouses if s in facts.tree.people]
            how_long = facts.distance([c for c, _ in early] + parents, f"up to {years} year{'s' if years != 1 else ''} ", "")
            yield Finding(
                "born-before-wedding", "review" if years >= 3 else "advice", 62 + min(10, years) if years >= 3 else 30, [c for c, _ in early] + parents, [family.id],
                f"Wedding of {facts.show(*parents) or family.id} ({facts.wedding(family)}): {_share([c for c, _ in early], len(children))} came "
                f"{how_long}earlier: {details}.", [wedding.raw, *(w.text for _, w in early)],
            )


def born_long_after_wedding(facts: Facts) -> Iterator[Finding]:
    for family in facts.tree.families.values():
        wedding = family.date("MARR")
        children = [(c, w) for c in facts.tree.natural_children(family) if (w := facts.born(c))] if wedding else []
        late = [(c, w) for c, w in children if LATEST_BIRTH_AFTER_WEDDING < gm.years_between(wedding.high, w.low) < 1000]
        if late:
            years = int(gm.years_between(wedding.high, max(w.low for _, w in late)))
            parents = [s for s in family.spouses if s in facts.tree.people]
            details = "; ".join(f"{facts.show(c)} ({facts.when(c, w.text)})" for c, w in late)
            how_long = facts.distance([c for c, _ in late] + parents, f"up to {years}", "many")
            yield Finding(
                "born-long-after-wedding", "review", 76, [c for c, _ in late] + parents, [family.id],
                f"Wedding of {facts.show(*parents) or family.id} ({facts.wedding(family)}): {_share([c for c, _ in late], len(children))} came "
                f"{how_long} years later: {details}.", [wedding.raw, *(w.text for _, w in late)],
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
        f"{facts.show(pid)} had married {facts.show(partner)} ({other.id}, {facts.wedding(other)}) before the birth of {_share([c for c, _ in fits], total)} "
        f"of {home.id} with {facts.show(*linked) or 'nobody'} ({of_home}): {details}. Which marriage do they belong to?",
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
            most = gm.years_between(born.low, wedding.high) if born else 0
            if born and 0 <= most < YOUNGEST_MARRIAGE + 4:
                sure = born.low_sure and not wedding.approx
                level = "advice" if most >= YOUNGEST_MARRIAGE + 2 else _level(sure and most < YOUNGEST_MARRIAGE)
                age = facts.distance(family.spouses, f"at most {int(most)}", "too young")
                yield Finding(
                    "marriage-age", level, {"error": 80, "review": 62, "advice": 30}[level], [pid], [family.id],
                    f"{facts.show(pid)} ({facts.when(pid, born.text)}) was {age} at the wedding "
                    f"({facts.wedding(family)}).", [born.text, wedding.raw],
                )


@dataclass(frozen=True, slots=True)
class _Union:
    family: gm.Family
    partner: str
    begin: gm.DateValue
    shown: str
    child: str = ""


def _unions(facts: Facts, pid: str) -> list[_Union]:
    """The marriages of one person in order, by wedding date or else by the first child."""
    out = []
    for family in facts.marriages[pid]:
        partner = next((s for s in family.spouses if s != pid and s in facts.tree.people), "")
        births = [(d, c) for c in facts.tree.natural_children(family) for d in _dated(facts.tree.people[c], "BIRT", "BAPM", "CHR") if d.ymd]
        begin, shown, child = family.date("MARR"), f"wedding {facts.wedding(family)}", ""
        if not begin and births:
            begin, child = min(births, key=lambda b: b[0].low)
            shown = f"first child {facts.when(child, begin.raw)}"
        if partner and begin and begin.high < gm.OPEN_HIGH:
            out.append(_Union(family, partner, begin, shown, child))
    return sorted(out, key=lambda u: u.begin.high)


def spouse_deaths(facts: Facts) -> Iterator[Finding]:
    """A later marriage while the first spouse lives. Often the two deaths were exchanged."""
    for pid in facts.tree.people:
        unions = _unions(facts, pid) if len(facts.marriages[pid]) > 1 else []
        for i, second in enumerate(unions):
            for first in unions[:i]:
                if first.partner == second.partner or not first.begin.high < second.begin.low:
                    continue
                yield from [*_remarriage(facts, pid, first, second)] or _two_weddings(facts, pid, first, second)


def _divorce_possible(day: int) -> bool:
    """After 1900 a second marriage does not show that the first husband or wife was dead."""
    return day > gm.day_number(1900, 1, 1)


def _remarriage(facts: Facts, pid: str, first: _Union, second: _Union) -> Iterator[Finding]:
    gone = facts.died(first.partner)
    if not gone or gone.low <= second.begin.high or gone.low == gm.OPEN_LOW:
        return
    if any(e.tag == "DIV" for e in first.family.events):
        return
    families, by = [first.family.id, second.family.id], second.shown.replace("date hidden", "(date hidden)")
    for other in (second.partner, pid):
        end = facts.died(other)
        after = POSTHUMOUS_DAYS if second.child and dict(facts.tree.parents_in(second.family)).get(other) == "father" else 0
        if end and end.high + after < second.begin.low and end.high_sure and gone.low_sure:
            yield Finding(
                "exchanged-deaths", "error", 92, [first.partner, other, *([pid] if other != pid else [])], families,
                f"The deaths of {facts.show(first.partner)} ({facts.when(first.partner, gone.text)}) and {facts.show(other)} "
                f"({facts.when(other, end.text)}) look exchanged: "
                f"{facts.show(pid)} was already with {facts.show(second.partner)} by the {by}.",
                [gone.text, end.text, second.begin.raw], [second.child],
            )
            return
    yield Finding(
        "remarried-too-early", "advice" if _divorce_possible(second.begin.low) else "review", 34, [pid, first.partner, second.partner], families,
        f"{facts.show(pid)} was with {facts.show(second.partner)} by the {by}, but the earlier spouse "
        f"{facts.show(first.partner)} {facts.when(first.partner, gone.text)}.", [gone.text, second.begin.raw], [second.child],
    )


def _two_weddings(facts: Facts, pid: str, first: _Union, second: _Union) -> Iterator[Finding]:
    """Two weddings in little more than a year, and nobody knows of a death between them. Widowers were quick, but rarely that quick."""
    gone, days = facts.died(first.partner), second.begin.low - first.begin.low
    may_lie_between = gone and gone.low <= second.begin.high and first.begin.low <= gone.high < gm.OPEN_HIGH  # also "BEF" the second wedding, never "AFT" alone
    if first.child or second.child or not all(u.begin.exact and u.begin.sure for u in (first, second)) or days > WEDDINGS_APART or {pid, first.partner, second.partner} & facts.living.keys():
        return
    if may_lie_between or any(e.tag == "DIV" for e in first.family.events):
        return
    yield Finding(
        "remarried-too-early", "review", 62, [pid, first.partner, second.partner], [first.family.id, second.family.id],
        f"{facts.show(pid)} married {facts.show(first.partner)} on {first.begin.raw} and {facts.show(second.partner)} only {hio.count(days, 'day')} later, and no death stands between the two. "
        "Often these are two people of one name, or one wedding with two records. Read both acts.", [first.begin.raw, second.begin.raw],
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
                f"The wedding of {facts.show(*parents) or family.id} ({when}) has exactly the same date as {what}.", [wedding.raw, what.split(" of ")[0]], compared=[*people, *parents],
            )


def _same_day(facts: Facts, family: gm.Family, parents: list[str], day: tuple) -> Iterator[tuple[str, list[str], list[str], bool]]:
    """(what, people, families, sure) for every other event of the household on that day."""
    children = facts.tree.natural_children(family)
    for cid in children:
        for own in facts.marriages[cid]:
            if own is not family and (value := own.date("MARR")) and value.ymd == day:
                yield f"the wedding of their child {facts.show(cid)}", list(dict.fromkeys([cid, *(pid for pid in own.spouses if pid in facts.tree.people)])), [own.id], True
    for pid in (*parents, *children):
        for what, tags in (("birth", ("BIRT",)), ("baptism", ("BAPM", "CHR")), ("death", ("DEAT",)), ("burial", ("BURI",))):
            value = facts.tree.people[pid].date(*tags)
            if value and value.ymd == day and not (what == "baptism" and facts.baptized_grown_up(facts.tree.people[pid])):  # converts and slaves were baptized for the wedding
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
    """Twins explain equal births and baptisms, one illness equal deaths of small children, and a disaster the deaths of parent and child."""
    older, younger = [p for p in people if p in parents], [p for p in people if p not in parents]
    who = "The couple" if not younger else "Brothers or sisters" if not older else "Parent and child"
    level, score, note = "review", 30, " It can be true, or one date was copied."
    if not older and any(_TWIN_WORDS.search(t) for p in people for t in facts.tree.people[p].texts):
        dates = {what: raw for what, raw in dates.items() if what == "death"}
        if not dates:
            return
    if not older and "death" not in dates:
        score, note = 45 if len(dates) == 1 else 28, " Twins, or one date copied."
    elif younger and _died_as_infants(facts, younger) and (not older or list(dates) == ["death"]):
        score, note = 25, " They died as small children, so one illness or birth may explain it."
    elif older and younger and list(dates) == ["death"]:
        score, note = 50, " An accident, a war or an epidemic can explain it, or one date was copied."
    elif older and younger or len(dates) > 1:
        level, score, note = "error", 82, ""
    hidden = any(p in facts.living for p in people)
    shown = " and ".join(f"{what} date ({'date hidden' if hidden else raw})" for what, raw in dates.items())
    yield Finding(
        "same-date-relatives", level, score, people, [family.id],
        f"{who} {facts.show(*people)} have exactly the same {shown}.{note}", [f"{what} {raw}" for what, raw in dates.items()], compared=people,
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
    if _told_apart(facts, a, b):
        return False
    return not _clash(facts.born(a), facts.born(b), years) and not _clash(facts.died(a), facts.died(b), years)


def _told_apart(facts: Facts, a: str, b: str) -> bool:
    """A man and a woman, or "the elder" and "the younger"."""
    pa, pb = facts.tree.people[a], facts.tree.people[b]
    return {pa.sex, pb.sex} == {"M", "F"} or bool(pa.key.marks and pb.key.marks and pa.key.marks != pb.key.marks)


def may_be_meant(facts: Facts, pid: str, namesake: str) -> bool:
    """Could an act about the one be about the other? Up to a generation older or younger.

    When one of them may be living, the answer must not depend on a hidden date. It is yes for everybody of the last 140 years, for somebody without any date,
    and where dates contradict each other.
    """
    living = {pid, namesake} & facts.living.keys()
    if len(living) != 1:
        return not _told_apart(facts, pid, namesake) if living else may_be_one(facts, pid, namesake, years=30)
    (hidden,), (shown,) = living, {pid, namesake} - living
    known = [window for window in (facts.born(shown), facts.died(shown)) if window]
    return not _told_apart(facts, pid, namesake) and (
        not known or min(window.high for window in known) >= gm.years_earlier(facts.first_living_day, 30)
        or not (facts.born(hidden) or facts.died(hidden)) or dates_disagree(facts.living[hidden]))


def outlived(facts: Facts, a: str, b: str) -> bool:
    """True when one of the two had died before a day on which the other lived. The name of a dead child was often given again."""
    for first, other in ((a, b), (b, a)):
        end = facts.died(first)
        alive = [*_dated(facts.tree.people[other], *_LIFE_EVENTS), *(d for f in facts.marriages[other] if (d := f.date("MARR")))]
        if end and end.high_sure and any(not d.approx and end.high < d.low < gm.OPEN_HIGH for d in alive):
            return True
    return False


def two_lives(facts: Facts, a: str, b: str) -> bool:
    """True when the dates show two people: their own, and those of parents, children, husbands and wives."""
    if not may_be_one(facts, a, b) or outlived(facts, a, b):
        return True
    limits = [facts.birth_limits[pid] for pid in (a, b)]
    if any(low > high for low, high in limits):
        return False  # one of the records contradicts itself
    return max(low for low, _ in limits) - min(high for _, high in limits) > 2 * gm.YEAR or _fathered_later(facts, a, b) or _fathered_later(facts, b, a)


def _fathered_later(facts: Facts, dead: str, other: str) -> bool:
    """A child of the one was born after the death of the other."""
    end = facts.died(dead)
    if not end or not end.high_sure:
        return False
    return any(
        (born := facts.born(cid)) and born.low_sure and end.high + (POSTHUMOUS_DAYS if role == "father" else 0) < born.low < gm.OPEN_HIGH
        for family in facts.marriages[other] for pid, role in facts.tree.parents_in(family) if pid == other
        for cid in facts.tree.natural_children(family) if cid != other and cid not in facts.living)


def _years_active(facts: Facts, family: gm.Family) -> tuple[int, int] | None:
    dates = [family.date("MARR")] + [facts.tree.people[c].born_or_baptized() for c in facts.tree.natural_children(family)]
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


def _couples(facts: Facts) -> list[gm.Family]:
    """Families with exactly one husband and one wife who both have a record."""
    people = facts.tree.people
    return [f for f in facts.tree.families.values() if len(f.husbands) == len(f.wives) == 1 and f.husbands[0] in people and f.wives[0] in people]


def _couple_groups(facts: Facts) -> Iterator[tuple[bool, list[gm.Family]]]:
    """(same people?, families) for every couple that stands more than once."""
    tree = facts.tree
    by_id: dict[tuple, list[gm.Family]] = defaultdict(list)
    by_name: dict[tuple, list[gm.Family]] = defaultdict(list)
    for family in _couples(facts):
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
        details = "; ".join(f"{f.id} ({facts.wedding(f)}, {hio.count(len(f.children), 'child', 'children')})" for f in families)
        lead = "The same two people" if same_ids else "Couples with the same names"
        yield Finding(
            "duplicate-couple", "review", score, people, [f.id for f in families],
            f"{lead} stand as {len(families)} families: {details}: {facts.show(*people)}. Never merge automatically.", weddings, compared=people,
        )


def _parent_names(facts: Facts, pid: str) -> str:
    for family in facts.homes[pid]:
        keys = [facts.tree.people[p].key for p, _ in facts.tree.parents_in(family)]
        if len(keys) == 2 and all(k.usable for k in keys):
            return " x ".join(sorted(k.full for k in keys))
    return ""


_SAME_EVENT = ((41, "birth", ("BIRT",)), (41, "baptism", ("BAPM", "CHR")), (39, "death", ("DEAT",)), (37, "burial", ("BURI",)))
_BORN_OR_BAPTIZED = "birth or baptism"  # the birthday on one card is the day of the baptism on the other


def _born_or_baptized_on(person: gm.Person) -> gm.DateValue | None:
    """The exact birthday, or else the exact day of the baptism.

    Many a birthday is a copy of the baptism. When only one of two cards of a person has been corrected to "before", this still brings them together.
    """
    return next((value for tags in (("BIRT",), ("BAPM", "CHR")) if (value := person.date(*tags)) and value.ymd), None)


def _look_alikes(facts: Facts, namesakes: list[str], same_name: bool) -> Iterator[tuple[int, str, str, list[str]]]:
    """(score, what, value, people) for people of one name who share an exact date, the names of both parents, or parents and the name of a partner."""
    def one(a: str, b: str) -> bool:
        if not may_be_one(facts, a, b) or close_kin(facts, a, b):
            return False
        return same_name or _one_name_fits_the_other(*(facts.tree.people[p].key for p in (a, b))) and bool(_relatives_of_one_name(facts, a, b))

    def apart(a: str, b: str) -> bool:
        """Without an exact date in common: not a brother or sister of the same name, born before or after the other's death."""
        return one(a, b) and not {f.id for f in facts.homes[a]} & {f.id for f in facts.homes[b]} and not two_lives(facts, a, b)

    def dated(day_of: Callable[[gm.Person], gm.DateValue | None]) -> Iterator[tuple[str, list[str]]]:
        by_date: dict[tuple, list[str]] = defaultdict(list)
        raw = {}
        for pid in namesakes:
            value = day_of(facts.tree.people[pid])
            if value and value.ymd:
                by_date[value.ymd].append(pid)
                raw.setdefault(value.ymd, value.raw)
        for ymd, people in by_date.items():
            yield from ((raw[ymd], group) for group in _clusters(people, one))

    for score, what, tags in _SAME_EVENT:
        yield from ((score, f"{what} date", day, group) for day, group in dated(lambda person: person.date(*tags)))
    yield from ((40, f"{_BORN_OR_BAPTIZED} date", day, group) for day, group in dated(_born_or_baptized_on))
    by_parents: dict[str, list[str]] = defaultdict(list)
    for pid in namesakes:
        if names := _parent_names(facts, pid):
            by_parents[names].append(pid)
    for names, people in by_parents.items():
        yield from ((31, "names of both parents", names, group) for group in _clusters(people, apart))
    by_partner: dict[tuple[str, str], list[str]] = defaultdict(list)
    for pid in namesakes:
        for home in facts.homes[pid]:
            for name in _partner_names(facts, pid):
                by_partner[(home.id, name)].append(pid)
    for (_, name), people in by_partner.items():
        groups = _clusters(people, lambda a, b: one_name(facts, a, b) and not outlived(facts, a, b))  # with two births, one of them is probably wrong
        yield from ((40, "parents, with a husband or wife of one name", name, group) for group in groups)


def _partner_names(facts: Facts, pid: str) -> set[str]:
    keys = [facts.tree.people[s].key for f in facts.marriages[pid] for s in f.spouses if s != pid and s in facts.tree.people]
    return {key.full for key in keys if key.usable}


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
            for what, value in _shared_days(person).items():
                if what != "burial":
                    by_day[(person.key.first, what, value.ymd)].append(person.id)
    by_family: dict[tuple, list[str]] = defaultdict(list)
    for family in facts.tree.families.values():
        for cid in facts.tree.natural_children(family):
            by_family[(family.id, facts.tree.people[cid].key.first)].append(cid)
    for groups, same_name in ((by_name, True), (by_family, True), (by_day, False)):
        yield from ((group, same_name) for group in groups.values() if len(group) > 1)


def duplicate_person(facts: Facts) -> Iterator[Finding]:
    """The same name and exact date, or the same name and parents. With another surname the relatives must have the same names too.

    Brothers and sisters of one name are common, so they also need a husband or wife of one name.
    """
    found = list(_repeated_people(facts))
    groups: dict[str, list[set[str]]] = defaultdict(list)
    for finding in found:
        for pid in finding.people:
            groups[pid].append(set(finding.people))
    yield from (f for f in found if not any(set(f.people) < group for group in groups[f.people[0]]))


def _repeated_people(facts: Facts) -> Iterator[Finding]:
    """Leaves out groups of which `one-person-other-parents` or `copies-differ` says more."""
    groups = [group for pairs in (_other_parents(facts), _unlike_copies(facts)) for group, _ in _joined(pairs)]
    done = _covered_by_couples(facts) | {tuple(sorted(pair)) for group in groups for pair in combinations(group, 2)}
    for namesakes, same_name in _namesakes(facts):
        for score, what, value, people in _look_alikes(facts, namesakes, same_name):
            pairs = {tuple(sorted(pair)) for pair in combinations(people, 2)}
            if pairs <= done:
                continue
            done |= pairs
            shown = f" ({facts.day(people, value)})" if what.endswith("date") else ""
            share = ["the name"] if same_name else ["the first name", _relatives_of_one_name(facts, people[0], people[1])]
            *most, last = dict.fromkeys([*share, f"the {what}{shown}"])
            yield Finding(
                "duplicate-person", "review", score if same_name else score - 5, people, [],
                f"{facts.show(*people)} may be one person entered {'twice' if len(people) == 2 else f'{len(people)} times'}: "
                f"they share {', '.join(most)} and {last}. Never merge automatically.", [what, value], compared=people,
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
                    pair = [elder, younger]
                    if facts.living.keys() & set(pair):
                        pair.sort()  # the order would say who was born first
                    shown = " and ".join(f"{facts.show(pid)} ({facts.when(pid, facts.born(pid).text)})" for pid in pair)
                    yield Finding(
                        "same-name-children", "review", 42, [grown, other], [family.id],
                        f"{shown} are children of one couple, and nothing shows that the elder died first. "
                        f"The husband, wife or children stand with {grown}: which of the two grew up?",
                        [facts.born(elder).text, facts.born(younger).text], compared=pair,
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
# Cards of one name that contradict each other
# --------------------------------------------------------------------------------------

_Pairs = dict[tuple[str, str], list]


def one_name(facts: Facts, a: str, b: str) -> bool:
    """One full name, or one first name and every surname of one card also on the other."""
    ka, kb = facts.tree.people[a].key, facts.tree.people[b].key
    return not _told_apart(facts, a, b) and (ka.full == kb.full or ka.first == kb.first and _one_name_fits_the_other(ka, kb))


def _exact_days(person: gm.Person) -> dict[str, gm.DateValue]:
    days = {what: person.date(*tags) for _, what, tags in _SAME_EVENT}
    return {what: value for what, value in days.items() if value and value.ymd}


def _shared_days(person: gm.Person) -> dict[str, gm.DateValue]:
    """The exact days by which two cards of one person are found: also the birthday of one that is the baptism of the other."""
    either = _born_or_baptized_on(person)
    return _exact_days(person) | ({_BORN_OR_BAPTIZED: either} if either else {})


def _one_name_one_day(facts: Facts) -> Iterator[tuple[str, str, str]]:
    days: dict[tuple, list[str]] = defaultdict(list)
    for person in facts.tree.people.values():
        for what, value in _shared_days(person).items() if person.key.usable else ():
            days[(person.key.first, what, value.ymd)].append(person.id)
    seen = set()
    for (_, what, _), people in sorted(days.items(), key=lambda item: item[0][1] == _BORN_OR_BAPTIZED):  # this one last, for the pairs that no other day has shown
        for a, b in combinations(people, 2):
            if (what != _BORN_OR_BAPTIZED or (a, b) not in seen) and one_name(facts, a, b) and not close_kin(facts, a, b):
                seen.add((a, b))
                yield what, a, b


def _joined(pairs: _Pairs) -> Iterator[tuple[list[str], list]]:
    """Pairs that share a member become one group with everything that is said of them, so that one mistake is reported once."""
    group: dict[str, dict[str, None]] = {}
    for pair in pairs:
        members = dict.fromkeys(m for p in pair for m in group.get(p, (p,)))
        group.update(dict.fromkeys(members, members))
    for members in {id(members): members for members in group.values()}.values():
        yield list(members), list(dict.fromkeys(item for pair, items in pairs.items() if pair[0] in members for item in items))


def _shared_day(facts: Facts, group: list[str]) -> tuple[str, str]:
    """("birth", "3 MAY 1750") for the first exact day that two people of the group have in common."""
    what, pid = next((what, a) for what, a, b in facts.one_day if a in group and b in group)
    return what, _shared_days(facts.tree.people[pid])[what].raw


def parent_ids(facts: Facts, pid: str, role: str) -> list[str]:
    return [parent for family in facts.homes[pid] for parent, r in facts.tree.parents_in(family) if r == role]


def other_first_name(facts: Facts, people: list[str], others: list[str]) -> bool:
    """Both sides are known and no first name of one fits the other. Two spellings of one name are one name."""
    keys = facts.tree.people
    answers = [gm.same_first_name(keys[a].key, keys[b].key) for a in people for b in others]
    return bool(answers) and all(answer is False for answer in answers)


def _other_parents(facts: Facts) -> _Pairs:
    """Pairs that may be one person, with "father" or "mother" where the two cards disagree."""
    out: _Pairs = {}
    for _, a, b in facts.one_day:
        if may_be_one(facts, a, b):
            roles = [r for r in ("father", "mother") if other_first_name(facts, parent_ids(facts, a, r), parent_ids(facts, b, r))]
            if roles:
                out[(a, b)] = roles
    return out


def one_person_other_parents(facts: Facts) -> Iterator[Finding]:
    """One name and one exact day, but another father or mother."""
    for group, roles in _joined(_other_parents(facts)):
        what, day = _shared_day(facts, group)
        parents = " and not the same ".join(f"{role} ({facts.show(*dict.fromkeys(i for p in group for i in parent_ids(facts, p, role)))})" for role in sorted(roles))
        yield Finding(
            "one-person-other-parents", "review", 86, group, list(dict.fromkeys(f.id for p in group for f in facts.homes[p])),
            f"{facts.show(*group)} have one name and one {what} date ({facts.day(group, day)}), but not the same {parents}. "
            f"Probably this is one person, and one link is wrong. Read the act of that day and take the parents from it.", [what, day, *sorted(roles)], compared=group,
        )


def _one_household(facts: Facts, a: str, b: str) -> bool:
    return any(family in facts.homes[b] for family in facts.homes[a])


def one_day_two_lives(facts: Facts) -> Iterator[Finding]:
    """One name and one exact day of death, but births years apart, or the other way round.

    Inside one family `same-date-relatives` speaks, and `copies-differ` where only one part of the other date differs.
    """
    slips = _unlike_copies(facts)
    pairs: _Pairs = {}
    for what, a, b in facts.one_day:
        if not (may_be_one(facts, a, b) or _one_household(facts, a, b) or (a, b) in slips):
            ends = "births" if _clash(facts.born(a), facts.born(b), 2) else "deaths"
            pairs.setdefault((a, b), []).append((what, _shared_days(facts.tree.people[a])[what].raw, ends))
    for group, said in _joined(pairs):
        what, day, ends = said[0]
        known = [w for p in group if (w := facts.born(p) if ends == "births" else facts.died(p)) and not w.held]
        gap = max(int(max(gm.years_between(y.high, x.low), gm.years_between(x.high, y.low))) for x, y in combinations(known, 2))
        yield Finding(
            "one-day-two-lives", "review", 80, group, [],
            f"{facts.show(*group)} have one name and one {what} date ({facts.day(group, day)}), but the {ends} lie at least {gap} years apart "
            f"({facts.day(group, listed(dict.fromkeys(w.text for w in known)))}). Either this is one person and one date is wrong, or the date was copied "
            f"from one card to the other. Read the act of that day and see whom it names.", [what, day, *(w.text for w in known)], compared=group,
        )


def _nearly_one_day(items: Iterable[tuple[tuple[int, int, int], str]]) -> Iterator[tuple[str, str, str]]:
    """(part, a, b) for two exact dates that differ in the year, the month or the day only."""
    alike: dict[tuple, list[tuple[int, str]]] = defaultdict(list)
    for ymd, item in items:
        for i, part in enumerate(("year", "month", "day")):
            alike[(part, *ymd[:i], *ymd[i + 1:])].append((ymd[i], item))
    for (part, *_), found in alike.items():
        yield from ((part, a, b) for (x, a), (y, b) in combinations(found, 2) if x != y)


def _names_of_relatives(facts: Facts, pid: str) -> set[tuple[str, ...]]:
    """The first names of both parents, and the full name of each husband or wife."""
    people = facts.tree.people
    names = set()
    for family in facts.homes[pid]:
        keys = {role: people[p].key for p, role in facts.tree.parents_in(family)}
        if len(keys) == 2 and all(k.usable for k in keys.values()):
            names.add((keys["father"].first, keys["mother"].first))
    return names | {(name,) for name in _partner_names(facts, pid)}


def _unlike_copies(facts: Facts) -> _Pairs:
    """Pairs of one full name with relatives of one name, and ("year", "birth") for a date that differs in one part only."""
    alike: dict[tuple, list[tuple[tuple, str]]] = defaultdict(list)
    for person in facts.tree.people.values():
        for relatives in _names_of_relatives(facts, person.id) if person.key.usable else ():
            for what, value in _exact_days(person).items():
                alike[(person.key.full, relatives, what)].append((value.ymd, person.id))
    out: _Pairs = {}
    for (_, _, what), items in alike.items():
        for part, a, b in _nearly_one_day(items):
            if not (_told_apart(facts, a, b) or _one_household(facts, a, b) or close_kin(facts, a, b)):
                out.setdefault((a, b), []).append((part, what))
    return out


def _slips(said: list[tuple[str, str]], days: Callable[[str], Iterable[str]]) -> str:
    """"another year of birth (3 APR 1860 and 3 APR 1861)" for each event that differs."""
    kinds = dict.fromkeys(what for _, what in said)
    return " and ".join(f"another {' or '.join(part for part, w in said if w == what)} of {what} ({listed(dict.fromkeys(days(what)))})" for what in kinds)


def copies_differ(facts: Facts) -> Iterator[Finding]:
    """Two cards of one person, or two families of one couple, with an exact date that differs in one part only."""
    for group, said in _joined(_unlike_copies(facts)):
        def days(what: str) -> list[str]:
            return [d[what].raw for p in group if what in (d := _exact_days(facts.tree.people[p]))]
        yield Finding(
            "copies-differ", "review", 78, group, [],
            f"{facts.show(*group)} have one name and relatives of one name, but {_slips(said, lambda what: [facts.day(group, d) for d in days(what)])}. "
            f"Probably this is one person. Look at the act, then correct every card.", [f"{what} {day}" for _, what in said for day in days(what)], compared=group,
        )
    yield from _unlike_weddings(facts)


def _parent_and_child(facts: Facts, a: gm.Family, b: gm.Family) -> bool:
    return any(c in b.spouses for c in a.children) or any(c in a.spouses for c in b.children)


def _unlike_weddings(facts: Facts) -> Iterator[Finding]:
    tree = facts.tree
    couples: dict[tuple, list[tuple[tuple, str]]] = defaultdict(list)
    for family in _couples(facts):
        day, keys = family.date("MARR"), [tree.people[p].key for p in family.spouses]
        if day and day.ymd and all(k.usable for k in keys):
            couples[tuple(k.full for k in keys)].append((day.ymd, family.id))
    pairs: _Pairs = {}
    for items in couples.values():
        for part, a, b in _nearly_one_day(items):
            one, other = tree.families[a], tree.families[b]
            if not (_parent_and_child(facts, one, other) or any(_told_apart(facts, x, y) for x, y in zip(one.spouses, other.spouses))):
                pairs[(a, b)] = [(part, "the wedding")]
    for group, said in _joined(pairs):
        families = [tree.families[f] for f in group]
        people = list(dict.fromkeys(p for f in families for p in f.spouses))
        yield Finding(
            "copies-differ", "review", 78, people, group,
            f"{listed(group)} are couples of the same names, but have {_slips(said, lambda _: [facts.day(people, f.date('MARR').raw) for f in families])}: "
            f"{facts.show(*people)}. Probably this is one wedding. Look at the act, then correct every family.", [f.date("MARR").raw for f in families], compared=people,
        )


def one_wedding_two_partners(facts: Facts) -> Iterator[Finding]:
    """One exact wedding day and one name of the husband, but wives with other first names, or the other way round."""
    tree = facts.tree
    for role, other in (("husband", "wife"), ("wife", "husband")):
        days: dict[tuple, list[gm.Family]] = defaultdict(list)
        for family in _couples(facts):
            day, key = family.date("MARR"), tree.people[_half(family, role)].key
            if day and day.ymd and key.usable:
                days[(key.full, day.ymd)].append(family)
        pairs: _Pairs = {(a.id, b.id): [] for group in days.values() for a, b in combinations(group, 2) if _two_partners(facts, a, b, role, other)}
        for group, _ in _joined(pairs):
            families = [tree.families[f] for f in group]
            same, partners = ([_half(f, r) for f in families] for r in (role, other))
            people = list(dict.fromkeys([*same, *partners]))
            yield Finding(
                "one-wedding-two-partners", "review", 84, people, group,
                f"{listed(group)} have one wedding day ({facts.day(people, families[0].date('MARR').raw)}). The {role} has the same name in each family "
                f"({facts.show(*dict.fromkeys(same))}), the {other} has not ({facts.show(*dict.fromkeys(partners))}). Probably the day of one wedding was copied, or a first name is wrong. "
                f"Read the act of that day and keep the date only on the couple that it names.", [families[0].date("MARR").raw], compared=people,
            )


def card(facts: Facts, pid: str, alike: Iterable[str] = ()) -> str:
    """A person with dates, parents and husband or wife, so that two cards can be compared."""
    if any(p in facts.living for p in (pid, *alike)):
        return facts.show(pid, alike=alike)
    people = facts.tree.people
    parents = [p for f in facts.homes[pid] for p in f.spouses if p in people]
    partners = [p for f in facts.marriages[pid] for p in f.spouses if p != pid and p in people]
    parts = [w.text for w in (facts.born(pid), facts.died(pid)) if w]
    parts += [f"child of {facts.show(*parents)}"] * bool(parents) + [f"married to {facts.show(*partners)}"] * bool(partners)
    return f"{facts.show(pid)} ({', '.join(parts) or 'no dates, no relatives'})"


def old_date_on_a_namesake(old: Facts, new: Facts) -> Iterator[Finding]:
    """For `before write`: an exact date was changed on one card, and another card of the same name has kept it.

    The tree does not show who is right. The other card may be a second card of this person, or the true owner of the date.
    """
    marks: list[tuple[tuple, bool, str]] = []
    for person in new.tree.people.values():
        before, now = old.tree.people.get(person.id), _exact_days(person)
        for what, day in _exact_days(before).items() if before and person.key.usable else ():
            marks.append(((person.key.first, what, day.ymd), what in now and now[what].ymd == day.ymd, person.id))
    for (_, what, _), changed, kept in _changed_and_kept(marks, lambda a, b: one_name(new, a, b) and not close_kin(new, a, b)):
        people, day = [*changed, *kept], _exact_days(old.tree.people[changed[0]])[what].raw
        first, second = (listed(card(new, p, people) for p in ids) for ids in (changed, kept))
        yield Finding(
            "old-date-on-a-namesake", "review", 88, people, [],
            f"You changed the {what} date of {first}, but {second} still {'has' if len(kept) == 1 else 'have'} the old one ({new.day(people, day)}). "
            f"Is it the same person? Then correct every card. If the date belongs to {listed(kept)}, say so in the note.", [what, day],
        )
    yield from _old_wedding_on_a_namesake(old, new)


def _old_wedding_on_a_namesake(old: Facts, new: Facts) -> Iterator[Finding]:
    families = new.tree.families
    marks: list[tuple[tuple, bool, str]] = []
    for family in _couples(new):
        before, now, keys = old.tree.families.get(family.id), family.date("MARR"), [new.tree.people[p].key for p in family.spouses]
        day = before.date("MARR") if before and all(k.usable for k in keys) else None
        if day and day.ymd:
            marks.append(((*(k.full for k in keys), day.ymd), bool(now and now.ymd == day.ymd), family.id))
    for _, changed, kept in _changed_and_kept(marks, lambda a, b: not _parent_and_child(new, families[a], families[b])):
        people, day = [p for f in (*changed, *kept) for p in families[f].spouses], old.tree.families[changed[0]].date("MARR").raw
        shown = {f: f"{f} ({new.show(*families[f].spouses, alike=people)})" for f in (*changed, *kept)}
        yield Finding(
            "old-date-on-a-namesake", "review", 88, list(dict.fromkeys(people)), [*changed, *kept],
            f"You changed the wedding day of {listed(shown[f] for f in changed)}, but {listed(shown[f] for f in kept)}, a couple of the same names, "
            f"still {'has' if len(kept) == 1 else 'have'} the old one ({new.day(people, day)}). Is it the same couple? Then correct every family. "
            f"If the date belongs to {listed(kept)}, say so in the note.", [day],
        )


def _changed_and_kept(marks: Iterable[tuple[tuple, bool, str]], one: Callable[[str, str], bool]) -> Iterator[tuple[tuple, list[str], list[str]]]:
    """(key, records that lost this date, records of the same name that still have it), from (key, kept?, record)."""
    changed: dict[tuple, list[str]] = defaultdict(list)
    kept: dict[tuple, list[str]] = defaultdict(list)
    for key, same, record in marks:
        (kept if same else changed)[key].append(record)
    for key, records in changed.items():
        groups: dict[tuple[str, ...], list[str]] = defaultdict(list)
        for record in records:
            groups[tuple(other for other in kept[key] if one(record, other))].append(record)
        yield from ((key, lost, list(others)) for others, lost in groups.items() if others)


def _half(family: gm.Family, role: str) -> str:
    return (family.husbands if role == "husband" else family.wives)[0]


def _two_partners(facts: Facts, a: gm.Family, b: gm.Family, role: str, other: str) -> bool:
    """False for two grooms of one name with other parents, who can have married on one day, and for parent and child, where `wedding-date-copied` speaks."""
    one, two = _half(a, role), _half(b, role)
    strangers = any(other_first_name(facts, parent_ids(facts, one, r), parent_ids(facts, two, r)) for r in ("father", "mother"))
    return (
        other_first_name(facts, [_half(a, other)], [_half(b, other)]) and not strangers
        and not _told_apart(facts, one, two) and not _parent_and_child(facts, a, b)
    )


# --------------------------------------------------------------------------------------
# Relatives named in the text of a record
# --------------------------------------------------------------------------------------

def _sexes(tree: gm.Tree, times: int = 9, marked: bool = False) -> dict[str, str]:
    """First names in this tree with the sex they nearly always have: more than `times` to one. Anything else is not a first name.

    `marked`: count only names such as "Rosa /Papoila/", where the GEDCOM file says which part is the first name.
    """
    counts: dict[str, Counter] = defaultdict(Counter)
    for person in tree.people.values():
        if person.key.first and (not marked or person.key.usable and "/" in person.key.raw):
            counts[person.key.first][person.sex] += 1
    out = {}
    for first, sexes in counts.items():
        men, women = sexes["M"], sexes["F"]
        out[first] = "M" if men > times * women else "F" if women > times * men else ""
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


def given_up_date(facts: Facts) -> Iterator[Finding]:
    """A date that still stands although a note or a source of the same card gives it up."""
    import given_up as gu  # it reads dates with same_facts, which needs this module

    for step in gu.still_standing(facts.tree):
        if any(pid in facts.living for pid in step.people):
            continue
        homes = [step.owner] if step.owner in facts.tree.families else []
        who = f"The family {step.owner} ({facts.show(*step.people)})" if homes else facts.show(step.owner)
        yield Finding(
            "given-up-date", "review", 72, list(step.people), homes,
            f"{who} still has the {step.event} {step.date}, but the note or source of this card gives that date up: {facts.quote(step.note)}", [step.event, step.date],
        )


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
        if any(nr.rather_about(statement, person, facts.tree.people[pid]) for role in ("father", "mother") for pid in linked.get(role, ())):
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
    hidden = person.id in facts.living or any(
        facts.unknown_may_be_living(person.id, "husband or wife" if role == "spouse" else role) or facts.living_names.people(name) for (role, _), name in unique.items())
    quote = "" if hidden else f" Text: {facts.quote(items[0][2], 160)}"
    named = "somebody else" if hidden else named
    return Finding(
        "note-parents" if relation == "parents" else "note-spouse", "review", (70 if relation == "parents" else 37) + (len(unique) > 1), [person.id, *against], [],
        f"{facts.show(person.id)}: a note or source names {named}, but the tree links {facts.show(*against)}.{quote}",
        [named],
    )


# --------------------------------------------------------------------------------------
# Names, sex, numbers and short fields
# --------------------------------------------------------------------------------------

# Names of women in one language and of men in another: a German Andrea and an Italian one.
_OF_BOTH_SEXES = frozenset("andrea nicola simone jean joan gabriele camille claude dominique robin kim".split())


def name_and_sex(facts: Facts) -> Iterator[Finding]:
    """A first name that nearly always belongs to the other sex. Two such people in one couple have probably changed places."""
    # Five to one is enough here, and a card without a family name counts too. With nine to one and full names only, 3 of 22 wrong cards stayed hidden.
    people, usual, seen = facts.tree.people, _sexes(facts.tree, 5, marked=True), set()

    def odd(pid: str) -> bool:
        person, key = people[pid], people[pid].key
        # "Chan Tai Man" without slashes can begin with the family name.
        clear = len(key.first) > 1 and ("/" in key.raw or not key.rest) and gm.strip_accents((gm.name_parts(key.raw)[0] or key.raw).split()[0]).lower() not in _OF_BOTH_SEXES
        return clear and key.first not in gm.UNKNOWN_WORDS and not key.nobody and person.sex in ("M", "F") and usual.get(key.first, "") not in ("", person.sex)

    for pid, person in people.items():
        if pid in seen or not odd(pid):
            continue
        families = facts.marriages[pid]
        other = next((s for f in families for s in f.spouses if s != pid and s in people and people[s].sex != person.sex and odd(s)), "")
        seen |= {pid, other}
        sex = "a man" if person.sex == "M" else "a woman"
        if other:
            text = (f"{facts.show(pid)} is recorded as {sex} and {facts.show(other)} as {'a woman' if person.sex == 'M' else 'a man'}, but in this tree both first names "
                    "nearly always belong to the other sex. Husband and wife have probably changed places. Correct both.")
        else:
            text = (f"{facts.show(pid)} is recorded as {sex}, but in this tree the first name nearly always belongs to {'a woman' if person.sex == 'M' else 'a man'}. "
                    "Read the act, then correct the sex or the name.")
        yield Finding("name-and-sex", "review", 79, [pid, other] if other else [pid], [f.id for f in families], text, [person.sex, person.key.first])


def _all_texts(tree: gm.Tree) -> Iterator[tuple[str, str]]:
    """(record, text) for every note, quotation and title of a person, a family or a source."""
    for record in (*tree.people.values(), *tree.families.values()):
        yield from ((record.id, text) for text in record.texts)
    yield from tree.sources.items()


def number_and_name(facts: Facts) -> Iterator[Finding]:
    """A record number in a text, beside the name of somebody else. A number without a record is only advice."""
    tree, firsts = facts.tree, _sexes(facts.tree)
    kinds = {re.sub(r"\d", "", pid) for pid in tree.people}
    others = {*tree.families, *tree.sources, *tree.notes}
    said: dict[tuple[str, str], tuple[str, dict[str, None]]] = {}
    for place, text in _all_texts(tree):
        for pid, name in tf.numbered_names(text):
            first = gm.name_key(name).first
            if first in firsts and pid not in others and re.sub(r"\d", "", pid) in kinds:
                said.setdefault((pid, first), (name, {}))[1][place] = None
    for (pid, first), (name, places) in said.items():
        shown = "another name" if _maybe_a_living_name(facts, pid, name) else f"\"{name}\""
        where = listed([*places][:3] + [f"{len(places) - 3} more"] * (len(places) > 3))
        people, families = [p for p in places if p in tree.people and p != pid][:3], [f for f in places if f in tree.families][:3]
        if pid not in tree.people:
            yield Finding("number-and-name", "advice", 18, people, families, f"{pid} ({shown}) in {where} is no record of this tree. Write the number that this person has now.", [pid, first])
            continue
        person = tree.people[pid]
        fits = {gm.same_first_name(gm.name_key(name), gm.name_key(n)) for n in person.names}
        also = any(gm.has_first_name(gm.name_key(value), first) for tag, value in person.other_names if tag in gm.NAME_LINES)  # not _PREVIOUS_NAME: that one was given up
        if False in fits and True not in fits and not also:
            yield Finding(
                "number-and-name", "review", 72, [pid, *people], families,
                f"The text in {where} calls {pid} {shown}, but this record is {facts.show(pid)}. The number or the name is wrong, or an old name was left behind. Correct the text.",
                [pid, first],
            )


def _maybe_a_living_name(facts: Facts, pid: str, name: str) -> bool:
    """The number or the name belongs to somebody who may be living."""
    return pid in facts.living or bool(facts.living_names.people(name))


_NAME_FIELDS = frozenset({"NAME", "GIVN", "SURN", "NICK", "NPFX", "NSFX", "_MARNM", "_AKA"})
_GREAT = r"(?:bis|tris|tetr|tatar|pent|hex)"
_KIN_WORD = re.compile(
    rf"\b(?:{_GREAT}?av[ôó]s?|{_GREAT}avos?|mãe|cunhad[oa]|sogr[oa]|aunt|uncle|grand(?:father|mother|pa|ma|son|daughter|parents?)|great[ -]?(?:grand\w+|aunt|uncle)|"
    r"\d+\s*(?:st|nd|rd|th|x|[ºªoa])?[\s.-]*(?:great\b|av[oôó]s?|cousin)|(?:pai|father|mother|wife|husband|widow|marido|esposa|mulher)(?=\s+(?:de|do|da|of)\b))(?!\w)", re.IGNORECASE)
# These can also be a name ("Tia", "Mae") or a title, so they count only behind the name or in brackets.
_KIN_WORD_BESIDE = re.compile(r"\b(?:pai|mae|ti[oa]|marido|esposa|mulher|cousin|husband|wife|nephew|niece)\b", re.IGNORECASE)
_BRACKETS = re.compile(r"\([^)]*\)?|\[[^\]]*\]?")


def relative_word_in_name(facts: Facts) -> Iterator[Finding]:
    """"8th great-grandfather" in a name is true for one reader only. Most such words stand below NAME, in the suffix."""
    for person in facts.tree.people.values():
        words = {}
        for tag, value in person.fields if not person.key.nobody else ():
            if tag in _NAME_FIELDS:
                value = unicodedata.normalize("NFC", value)
                beside = value if tag in ("NSFX", "_MARNM") else " ".join(_BRACKETS.findall(value))
                words |= dict.fromkeys(m[0].lower() for m in (*_KIN_WORD.finditer(value), *_KIN_WORD_BESIDE.finditer(beside)))
        if words:
            quoted = listed(f"\"{word}\"" for word in words)
            yield Finding(
                "relative-word-in-name", "advice", 22, [person.id], [],
                f"{facts.show(person.id)}: the name holds {quoted}. That says only what this person is to somebody else. Move it to a note.", [*words],
            )


_NOT_A_FEW_WORDS = re.compile(
    r"\.(?:jpe?g|jp2|tiff?|png|pdf|gif|bmp)\b|\bhttps?:|\bwww\.|(?:\b|_)m\d{3,5}\b|\bf\.\s?\d|\b(?:fls?|fol(?:io|ha)?s?)\b\.?\s*\d|\bpp?\.\s*\d", re.IGNORECASE)


def junk_in_field(facts: Facts) -> Iterator[Finding]:
    """A file name, a web address, a shelf code or a page number in a field for a name, a place or a cause."""
    tree = facts.tree
    owners = [(p.fields, [p.id], []) for p in tree.people.values()]
    owners += [(f.fields, [s for s in f.spouses if s in tree.people], [f.id]) for f in tree.families.values()]
    for fields, people, families in owners:
        found = {tag: value for tag, value in fields if _NOT_A_FEW_WORDS.search(value) or any(len(code) > 2 for code in vl.register_codes(value))}
        if found:
            hidden = any(p in facts.living for p in people)
            shown = listed(tag if hidden else f"{tag} ({facts.quote(value, 60)})" for tag, value in found.items())
            yield Finding(
                "junk-in-field", "advice", 24, people, families,
                f"{listed(families) or facts.show(*people)}: {shown} {'holds' if len(found) == 1 else 'hold'} a file name, a web address, a shelf code or a page number. Move it to the source.",
                [f"{tag} {value}" for tag, value in found.items()],
            )


# --------------------------------------------------------------------------------------
# Limits: "before" and "after"
# --------------------------------------------------------------------------------------

@dataclass(frozen=True, slots=True, order=True)
class _Sign:
    """A day before which somebody was born, or on which somebody was still alive, and the event that shows it."""

    day: int
    what: str
    date: str
    exact: bool = True  # False: it rests on a rule, such as "at least 14 at the wedding", so only the year is worth something
    child: str = ""
    family: str = ""  # for a wedding


def _sure(facts: Facts, value: gm.DateValue | None) -> gm.DateValue | None:
    """A date that may prove something. A year that has not come yet is a slip."""
    return value if value and value.sure and value.low <= facts.today else None


def _own_signs(facts: Facts, person: gm.Person) -> Iterator[tuple[str, str, gm.DateValue, str]]:
    """(tag, what, date, family) for each sure date of the person. A wedding with somebody who may be living is left out, because its date would give that person away."""
    for event in person.events:
        if (value := _sure(facts, event.date)) and (what := _LIFE_EVENTS.get(event.tag) or {"DEAT": "death", "BURI": "burial", "CREM": "burial"}.get(event.tag)):
            yield event.tag, f"the {what}", value, ""
    for family in facts.marriages[person.id]:
        if (value := _sure(facts, family.date("MARR"))) and not any(pid in facts.living for pid in family.spouses):
            yield "MARR", "the wedding", value, family.id


def _born_before(facts: Facts, person: gm.Person, children: list[tuple[str, str]], but: str = "") -> Iterator[_Sign]:
    """The own events, except the one with the tag `but`, and each child."""
    for tag, what, value, family in _own_signs(facts, person):
        if tag == "MARR" and value.high < gm.OPEN_HIGH:
            yield _Sign(gm.years_earlier(value.high, 14 if person.sex == "M" else 12), what, value.raw, False, family=family)
        elif tag != but and value.high < gm.OPEN_HIGH:
            yield _Sign(value.high, what, value.raw)
    for role, cid in children:
        child = facts.tree.people[cid]
        birth, baptism = _sure(facts, child.date("BIRT")), _sure(facts, child.date("BAPM", "CHR"))
        known = [(value.high, word, value.raw) for word, value in (("born", birth), ("baptized", baptism)) if value and value.high < gm.OPEN_HIGH]
        if known and not _no_baby(birth, baptism):
            day, word, raw = min(known)
            yield _Sign(gm.years_earlier(day, YOUNGEST_CERTAIN[role]), f"the child {facts.show(cid)}", f"{word} {raw}", False, cid)


def _alive_on(facts: Facts, person: gm.Person, children: list[tuple[str, str]]) -> Iterator[_Sign]:
    """The own events, and each child. A mother was alive at the birth. A father may have died up to nine months before it.

    A birthday that is also the day of the baptism may be a copy of it, and the mother may have died between the two.
    """
    for _, what, value, family in _own_signs(facts, person):
        if value.low > gm.OPEN_LOW:
            yield _Sign(value.low, what, value.raw, family=family)
    for role, cid in children:
        child = facts.tree.people[cid]
        birth, baptism = _sure(facts, child.date("BIRT")), _sure(facts, child.date("BAPM", "CHR"))
        if birth and baptism and birth.ymd and birth.low == baptism.low and not facts.says_born_that_day(child):
            birth = None
        days_before = 0 if role == "mother" else POSTHUMOUS_DAYS
        if _no_baby(birth, baptism):
            continue
        if birth and birth.low > gm.OPEN_LOW:
            yield _Sign(birth.low - days_before, f"the child {facts.show(cid)}", f"born {birth.raw}", role == "mother", cid)
        elif baptism and baptism.low > gm.OPEN_LOW and not facts.baptized_grown_up(child) and not _married_soon(facts, child, baptism):
            yield _Sign(baptism.low - 366 - days_before, f"the child {facts.show(cid)}", f"baptized {baptism.raw}", False, cid)


def _married_soon(facts: Facts, person: gm.Person, baptism: gm.DateValue) -> bool:
    """Married before the age of twelve, counted from the baptism. So it was not the baptism of a baby, or one of the two dates is somebody else's."""
    return any((value := _sure(facts, family.date("MARR"))) and value.high < baptism.low + int(GROWN_UP * gm.YEAR) for family in facts.marriages[person.id])


def _born_after(facts: Facts, person: gm.Person, children: list[tuple[str, str]]) -> Iterator[_Sign]:
    """What the baptism of a baby, a life of at most 105 years, and a parent who is not too old leave open. It shows whether another date can be true."""
    grown_up = facts.baptized_grown_up(person)
    for tag, what, value, _ in _own_signs(facts, person):
        if value.low > gm.OPEN_LOW:
            as_a_baby = tag in ("BAPM", "CHR") and not grown_up
            yield _Sign(value.low - 366 if as_a_baby else gm.years_earlier(value.low, LONGEST_LIFE), what, value.raw, False)
    for role, cid in children:
        child = facts.tree.people[cid]
        value = _sure(facts, child.date("BIRT") if facts.baptized_grown_up(child) else child.born_or_baptized())
        if value and value.low > gm.OPEN_LOW:
            yield _Sign(gm.years_earlier(value.low, OLDEST_CERTAIN[role]), f"the child {facts.show(cid)}", f"born or baptized {value.raw}", False)


def loose_limit(facts: Facts) -> Iterator[Finding]:
    """A birth "before" or a death "after" a day, where another date of the person or a child already gives a closer one.

    People who may be living are left out on every side, because the closer limit would give their date away.
    """
    children = _Lists()
    for _, pid, role, ids in facts.parent_pairs():
        for cid in ids:
            if cid not in facts.living:
                children.add(pid, (role, cid))
    loose = {}
    for person in facts.tree.people.values():
        if person.id in facts.living:
            continue
        births, deaths = ([*_dated(person, *tags)] for tags in (("BIRT",), ("DEAT", "BURI", "CREM")))
        mine = children[person.id]
        if births and all(value.sure and value.low == gm.OPEN_LOW for value in births):
            written = min(births, key=lambda value: value.high)
            sign = min(_born_before(facts, person, mine, but="BIRT"), default=None)
            if sign and written.high - sign.day >= LOOSE_LIMIT_DAYS:
                loose[person.id, "birth"] = (written.raw, sign, max((one for one in _born_after(facts, person, mine) if one.day > sign.day), default=None))
        if deaths and all(value.sure and value.high == gm.OPEN_HIGH for value in deaths):
            written = max(deaths, key=lambda value: value.low)
            sign = max(_alive_on(facts, person, mine), default=None)
            if sign and sign.day - written.low >= LOOSE_LIMIT_DAYS:
                last_days = (replace(one, day=gm.years_earlier(one.day, -LONGEST_LIFE)) for one in _born_before(facts, person, mine))
                loose[person.id, "death"] = (written.raw, sign, min((one for one in last_days if one.day < sign.day), default=None))
    doubts = _tried_out(facts, {key: sign for key, (_, sign, _) in loose.items()})
    for (pid, event), (raw, sign, against) in loose.items():
        yield _loose(facts, pid, event, raw, sign, against, doubts.get((pid, event)), begin_there=(sign.child, "birth") in loose)


def _closer(event: str, sign: _Sign) -> str:
    """The words to write. They are never too close: the day after or before an exact day, and a whole year where the limit rests on a rule."""
    before = event == "birth"
    limit = gm.day_text(sign.day + (1 if before else -1)) if sign.exact else gm.year_of(sign.day) + (1 if before else -1)
    return f"{'BEF' if before else 'AFT'} {limit}"


def _tried_out(facts: Facts, signs: dict[tuple[str, str], _Sign]) -> dict[tuple[str, str], Finding]:
    """Write all these limits into a copy of the tree and run the checks of lives and families on it.

    Gives the first finding, if any, that this limit brings up, or that already doubts the child or the wedding behind it.
    """
    if not signs:
        return {}
    checks = (
        event_order, late_baptism, lifespan, parent_age, born_after_parent_death, other_marriage, spouse_deaths, marriage_age, died_as_child,
        generation_gap, births_too_close, births_too_far_apart, born_long_after_wedding, born_before_wedding, undated_between,
    )
    people = dict(facts.tree.people)
    for (pid, event), sign in signs.items():
        tag = "BIRT" if event == "birth" else "DEAT"
        written = gm.Event(tag, gm.parse_date(_closer(event, sign)), True)
        people[pid] = replace(people[pid], events=[written, *(e for e in people[pid].events if e.tag != tag)])
    trial = Facts(replace(facts.tree, people=people), facts.today)
    trial.living = facts.living
    known = {(f.test, f.level, *sorted(f.records)) for check in checks for f in check(facts)}
    about: dict[str, list[Finding]] = _Lists()
    for finding in (f for check in checks for f in check(trial) if f.level != "advice"):
        for pid in dict.fromkeys((*finding.people, *finding.others)):
            about.add(pid, finding)
    doubts = {}
    for (pid, event), sign in signs.items():
        homes = {family.id for family in facts.marriages[pid]}
        of_child = [f for f in about[sign.child] if homes & set(f.families)]
        wedding = {f"{word}{sign.date}" for word in ("", "married ", "marriage ")}  # not "born 11 SEP 1932": a child who may be living can have the day of the wedding
        of_wedding = [f for f in about[pid] if sign.family and (sign.family in f.families or pid in f.others) and wedding.intersection(f.basis)]
        new = [f for f in about[pid] if (f.test, f.level, *sorted(f.records)) not in known]
        if found := [*of_child, *of_wedding, *new]:
            doubts[pid, event] = for_a_report(facts, min(found, key=lambda f: LEVELS.index(f.level)))
    return doubts


def _loose(facts: Facts, pid: str, event: str, raw: str, sign: _Sign, against: _Sign | None, doubt: Finding | None, begin_there: bool) -> Finding:
    closer = _closer(event, sign)
    doubt = None if against else doubt  # one reason is enough, and nothing of the report should depend on the other one
    wait = "Don't change the limit before you know which"
    if against:
        text = f"would mean {closer}, and that doesn't fit {against.what} ({against.date}). One of the two belongs to somebody else, or has a wrong year. {wait}"
    elif doubt:
        says = "finds a pair of records." if doubt.test == COMPARE else f"says: {doubt.message}"
        text = f"would mean {closer}. Then {doubt.test} {says} So one of these records belongs to somebody else, or has a wrong year. {wait}"
    elif begin_there:
        text = f"gives a closer limit, at least {closer}. Begin with the child: its own limit is too loose as well"
    else:
        text = f"gives a closer limit. If it is theirs, write {closer}"
    unsure = bool(against or doubt)
    return Finding(
        "loose-limit", "review" if unsure else "advice", 55 if unsure else 15, [pid], [],
        f"{facts.show(pid)}: the {event} is given as {raw}, but {sign.what} ({sign.date}) {text}.", [event, raw, sign.date, *([doubt.test] if doubt else [])],
        [*doubt.people, *doubt.others] if doubt else [],
    )


# --------------------------------------------------------------------------------------
# Acts that a record cites
# --------------------------------------------------------------------------------------

def birth_from_baptism(facts: Facts) -> Iterator[Finding]:
    """No exact baptism, and the birth has the day of a cited baptism. Where both stand in the tree, `birth-is-baptism` speaks."""
    tree = facts.tree
    for person in tree.people.values():
        birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
        if not birth or not birth.ymd or baptism and baptism.ymd:
            continue
        cited = [s for s in person.sources if tf.kinds_of_act(tree.titles.get(s, "")) == {"baptism"} and birth.ymd in tf.exact_days(tree.titles[s])]
        noted = any(birth.ymd in tf.baptism_days(text) for text in person.texts)
        if (cited or noted) and not facts.says_born_that_day(person, cited):
            where = f"the baptism in its source {listed(cited)}" if cited else "the baptism in its note"
            yield Finding(
                "birth-from-baptism", "review", 68, [person.id], [],
                f"{facts.show(person.id)}: the birth has the day of {where} ({facts.when(person.id, birth.raw)}). "
                f"Read the act for the day of birth, and enter the baptism with its own day.", [birth.raw, *cited],
            )


def title_date(facts: Facts) -> Iterator[Finding]:
    """The title of a source names these people, one kind of act and one day, and exactly one part of the day differs from the event."""
    tree = facts.tree
    owners = [([p.id], [], p.sources, _exact_days(p)) for p in tree.people.values()]
    owners += [([s for s in f.spouses if s in tree.people], [f.id], f.sources, {"wedding": d}) for f in tree.families.values() if (d := f.date("MARR")) and d.ymd]
    for people, families, sources, days in owners:
        firsts = {tree.people[p].key.first for p in people} - {""}
        titles = {s: tree.titles[s] for s in sources if tree.titles.get(s)} if firsts else {}
        for what, day in days.items():
            if any({day.ymd, (0, *day.ymd[1:])} & tf.exact_days(title) for title in titles.values()):
                continue  # a title has the day of the event
            for source, title in titles.items():
                written = tf.exact_days(title)
                part = _other_part(what, day.ymd, written)
                if part and tf.kinds_of_act(title) == {what} and firsts <= tf.capital_words(title):
                    dates = facts.day(people, f"{day.raw} and {tf.shown(*written)}")
                    yield Finding(
                        "title-date", "review", 60, people, families,
                        f"The {what} of {facts.show(*people)} and the title of its source {source} have another {part} ({dates}). "
                        f"Open the page and correct what is wrong: the date, the title or the source.", [what, day.raw, source, part],
                    )


def source_twice(facts: Facts) -> Iterator[Finding]:
    """Two sources whose titles name one book, one page, the same days, one kind of act and the same people."""
    tree, known = facts.tree, _sexes(facts.tree)
    citing: dict[str, set[str]] = defaultdict(set)
    for record in (*tree.people.values(), *tree.families.values()):
        for source in record.sources:
            citing[source].add(record.id)
    acts: dict[tuple, list[tuple]] = defaultdict(list)
    for source, title in tree.titles.items():
        place, days, kinds = tf.book_and_pages(title), tf.exact_days(title), tf.kinds_of_act(title)
        if place and days and kinds:
            acts[(place[0], days)].append((source, place[1], kinds, [name for name in tf.names_in_order(title) if name in known]))
    pairs: _Pairs = {}
    for items in acts.values():
        for (a, page, kind, names), (b, other_page, other_kind, other_names) in combinations(items, 2):
            if kind & other_kind and vl.same_page(page, other_page) and _one_act(names, other_names, bool(citing[a] & citing[b])):
                pairs[(a, b)] = []
    for sources, _ in _joined(pairs):
        yield Finding(
            "source-twice", "advice", 12, [], [],
            f"The titles of {listed(sources)} name the same book, page, day and kind of act. Compare the pages. If it is one act, keep one source and move the citations to it.", sources,
        )


def _one_act(names: list[str], others: list[str], cited_together: bool) -> bool:
    """Several acts of one day can stand on one page, so the names must agree too, or one record must cite both sources."""
    if not names or not others:
        return cited_together
    return names[0] == others[0] and (cited_together or set(names) <= set(others) or set(others) <= set(names))


def _other_part(what: str, day: tuple[int, int, int], written: Iterable[tuple[int, int, int]]) -> str:
    """The one part in which the only day of a title differs from the event.

    A few days after a birth or a death is no slip: a newspaper or a civil register was written later than the event.
    """
    others = [*written]
    if len(others) != 1 or what in ("birth", "death") and others[0][:2] == day[:2] and others[0][2] > day[2]:
        return ""
    return next((part for part, _, _ in _nearly_one_day([(day, "event"), (others[0], "title")])), "")


def _closed(value: gm.DateValue | None) -> bool:
    return bool(value and not value.approx and gm.OPEN_LOW < value.low <= value.high < gm.OPEN_HIGH)


def generation_gap(facts: Facts) -> Iterator[Finding]:
    """A child who married too soon after the wedding of the parents, or very long after it. The tests that know the birth speak first."""
    tree = facts.tree
    for family in tree.families.values():
        wedding = family.date("MARR")
        for cid in tree.natural_children(family) if _closed(wedding) else ():
            days = [(day, f) for f in facts.marriages[cid] if _closed(day := f.date("MARR"))]
            if not days:
                continue
            own, home = min(days, key=lambda pair: pair[0].low)
            most, least = gm.years_between(wedding.low, own.high), gm.years_between(wedding.high, own.low)
            parents = [p for p in family.spouses if p in tree.people]
            everybody = [cid, *parents, *home.spouses]
            both = facts.day(everybody, f"{own.raw} and {wedding.raw}")
            if most < YOUNGEST_GENERATION and not _birth_says_it(facts, cid, wedding, own):
                how = f"only {int(most)} year{'s' if most >= 2 else ''} after" if most >= 1 else "in the same year as" if most >= 0 else "before"
                how = facts.distance(everybody, how, "too early, compared with")
                yield Finding(
                    "generation-gap", "review", 56, [cid, *parents], [family.id],
                    f"{facts.show(cid)} married {how} the wedding of the parents {facts.show(*parents)} ({both}). "
                    f"One date is wrong, or this is a child of an earlier marriage, or of other parents. Read both wedding acts.", [wedding.raw, own.raw], home.spouses,
                )
            elif least > LONGEST_GENERATION and not _birth_explains_it(facts, cid, wedding):
                yield Finding(
                    "generation-gap", "advice", 35, [cid, *parents], [family.id],
                    f"{facts.show(cid)} has no exact birth date and married {facts.distance(everybody, str(int(least)), 'too many')} years after the wedding of the parents "
                    f"{facts.show(*parents)} ({both}). Is a generation missing, or was this a second wedding? Look for another person of this name in between.",
                    [wedding.raw, own.raw], home.spouses,
                )


def _birth_says_it(facts: Facts, cid: str, wedding: gm.DateValue, own: gm.DateValue) -> bool:
    """The birth of the child already shows the conflict, so another test speaks about it."""
    born = facts.born(cid)
    return bool(born and (born.high_sure and 366 < wedding.low - born.high < 10 ** 6 or 0 <= gm.years_between(born.low, own.high) < YOUNGEST_MARRIAGE + 4))


def _birth_explains_it(facts: Facts, cid: str, wedding: gm.DateValue) -> bool:
    """An exact birth shows how old the child was at the wedding. For a late birth `born-long-after-wedding` speaks."""
    born = facts.born(cid)
    return bool({"birth", "baptism"} & _exact_days(facts.tree.people[cid]).keys() or born and gm.years_between(wedding.high, born.low) > LATEST_BIRTH_AFTER_WEDDING)


_KINSHIP = re.compile(
    r"dispens|consang|\bgra[ud]o?s?\b|\bdegr[eé]|\bcousin|\bprim[oa]s?\b|\bcugin|kinship|parentes|\bafinid|\baffinit|common ancest|\bverwandt", re.IGNORECASE)


def _steps_up(facts: Facts, pid: str) -> dict[str, int]:
    """The person and the ancestors up to KIN_STEPS, with the number of steps up to each."""
    found, row = {pid: 0}, [pid]
    for step in range(1, KIN_STEPS + 1):
        parents = [q for p in row for home in facts.homes[p] for q, _ in facts.tree.parents_in(home)]
        row = [q for q in dict.fromkeys(parents) if q not in found]
        found |= dict.fromkeys(row, step)
    return found


def own_ancestor(facts: Facts) -> Iterator[Finding]:
    """Up from parent to parent, and back at the same person. A program that draws such a tree can run in circles."""
    up: dict[str, dict[str, str]] = defaultdict(dict)
    for family in facts.tree.families.values():
        for cid in facts.tree.natural_children(family):
            up[cid].update(dict.fromkeys(family.spouses, family.id))
    told: set[str] = set()
    for loop in sorted(gm.circles({cid: list(parents) for cid, parents in up.items()}), key=lambda loop: (len(loop), loop)):
        if not told & {*loop}:
            families = [up[cid][parent] for cid, parent in zip(loop, (*loop[1:], loop[0]))]
            yield Finding(
                "own-ancestor", "error", 97, loop, list(dict.fromkeys(families)),
                f"These links make somebody their own ancestor: {', child of '.join(facts.show(pid) for pid in (*loop, loop[0]))}. One of them is wrong.", families)
        told |= {*loop}


def kin_couple(facts: Facts) -> Iterator[Finding]:
    """Husband and wife with a common ancestor, and no word about it. Only advice, unless they are brother and sister: such couples were real, and some acts are silent."""
    tree = facts.tree
    end = gm.day_number(LAST_DISPENSATIONS, 1, 1)
    for family in tree.families.values():
        pair, wedding = [p for p in family.spouses if p in tree.people], family.date("MARR")
        if len(pair) != 2:
            continue
        steps = [_steps_up(facts, p) for p in pair]
        common = steps[0].keys() & steps[1].keys()
        parents = [p for p in common if steps[0][p] == steps[1][p] == 1]
        if line := [(old, young) for old, young in (pair, pair[::-1]) if old in common]:
            (old, young), *_ = line
            far = steps[pair.index(young)][old]
            yield Finding(
                "kin-couple", "error", 92, [old, young], [family.id],
                f"{facts.show(old)} is an ancestor of {facts.show(young)}, {hio.count(far, 'step')} up, and the two stand as husband and wife. One link is wrong.", [str(far)])
            continue
        if parents:
            yield Finding(
                "kin-couple", "error", 90, [*pair, *parents], [family.id],
                f"{facts.show(*pair)} stand as husband and wife, but in this tree they have {'the same parents' if len(parents) > 1 else 'a parent in common'}: {facts.show(*parents)}. "
                f"One link is wrong. Often these are the parents of only one of the two.", parents)
            continue
        if not common or (wedding.low >= end if wedding and wedding.known else any(p in facts.living for p in pair)) or any(_KINSHIP.search(text) for text in (*family.texts, *(tree.sources.get(s, "") for s in family.sources))):
            continue
        near = {p: (max(steps[0][p], steps[1][p]), steps[0][p] + steps[1][p]) for p in common}
        who = [p for p in steps[0] if near.get(p) == min(near.values())][:2]
        up = [str(s[who[0]]) for s in steps]
        yield Finding(
            "kin-couple", "advice", 38, [*pair, *who], [family.id],
            f"In this tree {facts.show(*pair)} have {'common ancestors' if len(who) > 1 else 'a common ancestor'} {' and '.join(up)} steps up: {facts.show(*who)}. "
            f"A church wedding then needed a dispensation, and no note or source of this family names one. Read the wedding act and check every parent link between them. "
            f"A silent act alone proves nothing.", [*up, *who],
        )


# --------------------------------------------------------------------------------------
# Connection and privacy
# --------------------------------------------------------------------------------------

def unconnected(facts: Facts) -> Iterator[Finding]:
    linked = {pid for f in facts.tree.families.values() if len(set(f.spouses + f.children)) > 1 for pid in f.spouses + f.children}
    for person in facts.tree.people.values():
        if person.id not in linked and not person.associated:
            yield Finding("unconnected", "advice", 30, [person.id], [], f"{facts.show(person.id)} is not linked to anyone.", [])


@dataclass(frozen=True, slots=True)
class _OwnDates:
    """What the own dates of a person say about the birth: not before `low`, seldom before `usual`, not after `high`.

    `seen`: the last day with a sign of life. `end`: the last possible day of the death. `end_doubted`: another own date, or a child, contradicts it.
    """

    low: int
    usual: int
    high: int
    seen: int
    end: int
    end_doubted: bool


_END = frozenset({"DEAT", "BURI", "CREM", "PROB"})
# Years. Above the first number a birth date with a wrong century is likelier than such an age at home or at a wedding. The others are seldom reached.
_GREAT_AGE, _USUAL_AGE, _USUAL_AGE_AT_WEDDING = 99, 90, 60


def _last_day(value: gm.DateValue) -> int:
    """The day from which a date shows somebody alive. "To 1995" and "before 1975" have no beginning, so there it is their end."""
    return value.low if value.low > gm.OPEN_LOW else value.high


def _stated(value: gm.DateValue) -> int:
    """The day against which a contradiction is measured. "About 1902" reaches to 1912, but what it says is 1902."""
    return (value.low + value.high) // 2 if value.approx and value.low > gm.OPEN_LOW else value.high


def _own_dates(facts: Facts, person: gm.Person) -> _OwnDates:
    """From the birth, and from every date that shows the person alive. When they contradict each other, the later ones count.

    Born in 1859 and at home in 1990: one of the two is a slip, and whoever takes the first for right may publish somebody who is living.
    A line that no test knows, such as FACT, can show that somebody is living, but not that somebody is dead.
    """
    families, recent = facts.marriages[person.id], facts.first_living_day
    events = [(e.tag, e.date) for e in person.events if e.date and e.date.known]
    signs = [(tag, value) for tag, value in events if tag not in _END]
    signs += [("other", value) for value in person.other_dates if _last_day(value) >= recent]
    signs += [(e.tag if e.tag == "MARR" else "couple", e.date) for family in families for e in family.events if e.date and e.date.known]
    signs += [("couple", value) for family in families for value in family.other_dates if _last_day(value) >= recent]
    birth, baptism = person.date("BIRT"), person.date("BAPM", "CHR")
    born = birth or baptism
    end = min((value.high for tag, value in events if tag in _END), default=gm.OPEN_HIGH)  # a probate comes after the death too
    agree = born is not None and born.low <= end and born.high < recent  # a birth and a death long ago: two facts, which no single slip explains
    doubted = end < gm.OPEN_HIGH and not agree and (born is not None and end < born.low or _alive_after(facts, person, signs, end))
    if not doubted:  # what comes after the death is a memorial, a prize or a slip
        signs = [(tag, value) for tag, value in signs if end == gm.OPEN_HIGH or _last_day(value) <= _after(end, 1)]
    died = [] if doubted else [(tag, value) for tag, value in events if tag in _END]
    alive = max((_last_day(value) for _, value in signs), default=gm.OPEN_LOW)
    married = max((_last_day(value) for tag, value in signs if tag == "MARR"), default=gm.OPEN_LOW)
    seen = max([alive, *(value.low for tag, value in died if tag == "DEAT" or tag != "PROB" and not person.date("DEAT"))])
    low = gm.OPEN_LOW if seen == gm.OPEN_LOW else _after(seen, -(_GREAT_AGE if alive == seen >= recent else LIVING_YEARS))
    if birth and birth.low > gm.OPEN_LOW:
        low = max(low, birth.low)
    elif baptism and not (birth and birth.high < baptism.low):
        low = max(low, baptism.low)
    ends = [(value, GROWN_UP if tag in ("MARR", "couple") else 0) for tag, value in (*signs, *died) if value.high < gm.OPEN_HIGH]
    high = min((_after(value.high, -years) for value, years in ends if _after(_stated(value), -years) >= low), default=gm.OPEN_HIGH)
    usual = max(_after(seen, -_USUAL_AGE), _after(married, -_USUAL_AGE_AT_WEDDING))
    return _OwnDates(low, max(low, min(usual, high)), high, seen, end, doubted)


def _alive_after(facts: Facts, person: gm.Person, signs: list[tuple[str, gm.DateValue]], end: int) -> bool:
    """Does something of the last 110 years show the person alive well after the death? Then a date is wrong, or two people of one name are mixed.

    A wedding or a child a year after it, a home ten years after it. Other things can come long after a death, such as a memorial: for them 90 years.
    """
    def later(years: int) -> int:
        return max(_after(end, years), facts.first_living_day)

    after = {"MARR": 1, "couple": 1} | dict.fromkeys(_LIFE_EVENTS, 10)
    if any(_last_day(value) > later(after.get(tag, _USUAL_AGE)) for tag, value in signs):
        return True
    people = facts.tree.people
    births = [value.low for family in facts.marriages[person.id] for cid in family.children if cid in people and (value := people[cid].date("BIRT"))]
    return any(day > later(1) for day in births)


_DONE = {"BIRT": "born", "BAPM": "baptized", "CHR": "baptized", "DEAT": "died", "BURI": "buried", "CREM": "buried", "MARR": "married"}
STEPS = 6  # from relative to relative. In our tree a longer way found nothing new.
NEW_FAMILY = "@NEW@"  # a link that somebody wants to make: what it breaks is told first


@dataclass(frozen=True)
class _Born:
    """The first and the last day on which somebody can have been born, by own dates alone. `after` and `before` are the dates that say so."""
    low: int = gm.OPEN_LOW
    high: int = gm.OPEN_HIGH
    after: str = ""
    before: str = ""
    weddings: tuple[str, ...] = ()  # the families, when such a date is a wedding
    gone: int = gm.OPEN_HIGH  # dead by this day, as `end` says
    end: str = ""


@dataclass(frozen=True)
class _Clashing:
    """A way from relative to relative. The last one was born on `day` at the earliest, and that is `days` too late for the own dates.

    With `death`, it is the last but one who was born on that day at the earliest, and the last one, a parent or a partner, had died before.
    """
    people: tuple[str, ...]
    families: tuple[str, ...] = ()
    words: tuple[str, ...] = ()
    day: int = 0
    days: int = 0
    death: str = ""
    apart: int = 0  # the years between the two births at the most, or the days that a child can be born after the death of a parent


def _born_by_own_dates(facts: Facts, person: gm.Person) -> _Born:
    if person.id in facts.living:
        return _Born()
    low, high, gone = (gm.OPEN_LOW, "", ""), (gm.OPEN_HIGH, "", ""), (gm.OPEN_HIGH, "")
    died = (death := person.date("DEAT")) is not None and death.known
    for tag, what, value, family in _own_signs(facts, person):
        if died and tag in ("BURI", "CREM"):
            continue  # a grave can be moved a hundred years later
        text = f"{_DONE[tag]} {value.raw}" if tag in _DONE else f"{what.removeprefix('the ')} {value.raw}"
        if tag in ("DEAT", "BURI", "CREM") and value.high < gm.OPEN_HIGH:
            gone = min(gone, (value.high, text))
        baby = tag in ("BAPM", "CHR") and not facts.baptized_grown_up(person)
        if value.low > gm.OPEN_LOW:
            alive = value.low - BURIED_WITHIN if tag in ("BURI", "CREM") else value.low
            low = max(low, (value.low if tag == "BIRT" else value.low - 366 if baby else gm.years_earlier(alive, LONGEST_LIFE), text, family))
        if value.high < gm.OPEN_HIGH:
            high = min(high, (gm.years_earlier(value.high, _youngest_at_wedding(person)) if tag == "MARR" else value.high, text, family))
    if gone[0] < gm.OPEN_HIGH:
        last, role, family = _born_by_then(facts, person.id, gone[0])
        high = min(high, (last, f"{gone[1]} {role}", family))
    return _Born(low[0], high[0], low[1], high[1], tuple(filter(None, (low[2], high[2]))), *gone)


def undated_between(facts: Facts) -> Iterator[Finding]:
    """Two dates that cannot both be right, and nobody sees it because one of the people, or somebody between them, has no birth date, or a wedding has none.

    A woman born in 1847 has a son without a date, and his son was born in 1868. Each birth that is known gives the first possible
    birth of every relative: at least 13 or 14 years after a parent, at most 52 or 80 years before a child, at most 80 years before a
    husband or wife. That day must not be too late for the own dates, nor for the death of a parent, a husband or a wife.

    Somebody who may be living shows no date. Only a new link is compared with that: whoever is living was born less than 110 years ago.
    """
    own, near, ends = facts.birth_steps
    clashes: list[_Clashing] = []
    for start, born in own.items():
        low = facts.first_living_day if start in facts.living and NEW_FAMILY in facts.tree.families else born.low
        if not gm.OPEN_LOW < low <= born.high:
            continue
        first, ways = {start: low}, deque([_Clashing((start,), day=low)])
        while ways:
            way = ways.popleft()
            here = way.people[-1]
            if way.day < first[here]:
                continue  # a way that says more about this person is waiting
            for pid, family, word, last in ends[here]:
                late = _Clashing((*way.people, pid), (*way.families, family), (*way.words, word), way.day, way.day - last, word, last - own[pid].gone)
                if late.days > 0 and pid not in way.people and not _seen_by_another_test(facts, late):
                    clashes.append(late)
            for pid, family, word, years in near[here]:
                day = gm.years_earlier(way.day, -years)
                if pid in way.people or day <= max(first.get(pid, gm.OPEN_LOW), own[pid].low) or own[pid].low > own[pid].high:
                    continue  # the own dates say more, or contradict each other
                first[pid] = day
                longer = _Clashing((*way.people, pid), (*way.families, family), (*way.words, word), day, day - own[pid].high, apart=way.apart - years)
                if longer.days > 0:
                    clashes += [longer] if not _seen_by_another_test(facts, longer) else []
                elif len(longer.words) < STEPS:
                    ways.append(longer)
    for group in _sharing_people(clashes):
        way = min(group, key=lambda way: (NEW_FAMILY not in way.families, len(way.people), -way.days, way.people))
        dates = {pid: text for other in group for pid, text in ((other.people[0], own[other.people[0]].after), (other.people[-1], own[other.people[-1]].end if other.death else own[other.people[-1]].before))}
        yield _not_together(facts, own, way, {pid: dates[pid] for pid in sorted(dates.keys() - {*way.people})})


_Steps = dict[str, list[tuple[str, str, str, int]]]


def _steps(facts: Facts, own: dict[str, _Born]) -> tuple[_Steps, _Steps]:
    """Person -> (relative, family, word, years from birth to birth at the least), and person -> (relative, family, word, last possible birth because the relative died).

    When a wedding has a date, other tests compare it with the births and deaths of the couple.
    """
    near, ends = defaultdict(list), defaultdict(list)
    for family, pid, role, children in facts.parent_pairs():
        for cid in children:
            near[pid].append((cid, family.id, f"{role} of", YOUNGEST_CERTAIN[role]))
            near[cid].append((pid, family.id, "child of", -OLDEST_CERTAIN[role]))
            ends[cid].append((pid, family.id, "child of", own[pid].gone + (POSTHUMOUS_DAYS if role == "father" else 0)))
    for family in facts.tree.families.values():
        if (wedding := family.date("MARR")) and wedding.sure:
            continue
        couple = [pid for pid in family.spouses if pid in own]
        for pid, other in ((a, b) for a in couple for b in couple if a != b):
            word, gone = "husband of" if pid in family.husbands else "wife of", own[other].gone
            near[pid].append((other, family.id, word, -COUPLE_CERTAIN))
            ends[pid].append((other, family.id, word, gm.years_earlier(gone, _youngest_at_wedding(facts.tree.people[pid])) if gone < gm.OPEN_HIGH else gone))
    return near, ends


def _birth_limits(own: dict[str, _Born], near: _Steps, ends: _Steps) -> dict[str, tuple[int, int]]:
    low, high = {pid: born.low for pid, born in own.items()}, {pid: born.high for pid, born in own.items()}
    for pid, relatives in near.items():
        for other, _, _, years in relatives:
            if own[pid].low > gm.OPEN_LOW:
                low[other] = max(low[other], gm.years_earlier(own[pid].low, -years))
            if own[other].high < gm.OPEN_HIGH:
                high[pid] = min(high[pid], gm.years_earlier(own[other].high, years))
    for pid, relatives in ends.items():
        high[pid] = min([high[pid], *(last for *_, last in relatives)])
    return {pid: (low[pid], high[pid]) for pid in own}


def _not_together(facts: Facts, own: dict[str, _Born], way: _Clashing, more: dict[str, str]) -> Finding:
    """`more`: others for whom the same dates do not fit, with their date."""
    start, end, living = own[way.people[0]], own[way.people[-1]], way.people[0] in facts.living
    end_text = end.end if way.death else end.before
    dated = {pid for pid in way.people if any(event.date or event.held for event in facts.tree.people[pid].events)}
    texts = [start.after, *(own[pid].before or own[pid].after or ("no sure date" if pid in dated else "no date") for pid in way.people[1:-1]), end_text]
    who = [f"{facts.show(pid)}{'' if pid in facts.living else f' ({text})'}" for pid, text in zip(way.people, texts)]
    one = facts.show(way.people[-2]) if way.death else "the last one"
    says = [
        f"{'If the first one is living,' if living else 'By the first date'} {one} was born in {gm.year_of(way.day)} at the earliest",
        {"": "", "child of": "The parent was dead by then"}.get(way.death, "That is too late for this marriage"),
        f"One date or one link is wrong{', or the first one died long ago' if living else ''}",
        f"The same happens with {hio.count(len(more), 'other relative')}: {facts.show(*list(more)[:5])}{', and more' if len(more) > 5 else ''}" if more else "",
    ]
    return Finding(
        "undated-between", "review" if living or start.after.startswith("baptized") else "error", 76 + min(15, int(way.days / gm.YEAR / 10)),
        list(way.people), list(dict.fromkeys((*way.families, *start.weddings, *end.weddings))),
        f"These dates do not fit together: {who[0]}{''.join(f', {word} {one}' for word, one in zip(way.words, who[1:]))}. {'. '.join(filter(None, says))}.",
        ["possibly living" if living else start.after, end_text, *(f"{pid} {text}" for pid, text in more.items())], [*more],
    )


def _seen_by_another_test(facts: Facts, way: _Clashing) -> bool:
    """parent-age, births-too-far-apart and born-after-parent-death compare two people directly. They use one date of each: a vague birth, or one on hold, hides from them what the other dates say."""
    start, end = way.people[0], way.people[-1]
    if len(way.people) > 3 or {"husband of", "wife of"} & {*way.words} or way.death and len(way.people) > 2:
        return False
    first, last = facts.born(start), facts.died(end) if way.death else facts.born(end)
    if way.words == ("child of",) and first and (gone := facts.died(end)) and not first.held and first.low - gone.high > POSTHUMOUS_DAYS:
        return True
    if not first or not last or first.held or last.held or first.low - last.high <= way.apart * (1 if way.death else gm.YEAR):
        return False
    mothers = [{pid for family in facts.homes[child] for pid, role in facts.tree.parents_in(family) if role == "mother"} for child in (start, end)]
    return len(way.people) == 2 or bool(mothers[0] & mothers[1])


def _sharing_people(clashes: list[_Clashing]) -> list[list[_Clashing]]:
    """One wrong link gives many pairs of dates. Those with a person in common are told once."""
    groups: list[tuple[set[str], list[_Clashing]]] = []
    for clash in clashes:
        people, mine = {*clash.people}, [clash]
        for group in [group for group in groups if group[0] & people]:
            groups.remove(group)
            people |= group[0]
            mine = group[1] + mine
        groups.append((people, mine))
    return [mine for _, mine in groups]


# Years between parent and child, and between partners. Wide, because they decide who counts as dead.
_YOUNGEST, _OLDEST, _PARTNERS = 12, 80, 50
# At most so many years after a person a relative of this kind can have been born.
YEARS_LATER = {"father": -_YOUNGEST, "mother": -_YOUNGEST, "husband or wife": _PARTNERS, "child": _OLDEST}
# From the birth of a person to the birth of a relative: almost never fewer years, seldom fewer, seldom more, and never more. Where an old and
# a recent date do not fit together by the numbers in the middle, one date or one link is probably wrong. The first one is for two dates side by side.
_YEARS_TO_CHILD = {"mother": (13, 16, 46, _OLDEST), "father": (14, 16, 54, _OLDEST)}
_YEARS_TO_PARENT = {"mother": (-52, -46, -16, -_YOUNGEST), "father": (-70, -54, -16, -_YOUNGEST)}
_YEARS_TO_PARTNER = (-40, -24, 24, _PARTNERS)
_Years = tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class _Births:
    """`latest`: the latest day on which each person can have been born. `not_believed`: people for whom something far older was not believed, their own
    date or what a relative shows, because something recent contradicts it. `deaths_not_believed`: those of them where that is the death."""

    latest: dict[str, int]
    not_believed: set[str]
    deaths_not_believed: set[str]


_Link = tuple[str, _Years, str]


def _links(tree: gm.Tree) -> dict[str, list[_Link]]:
    """Person -> (relative, years, family): what the birth of the person says about the birth of a parent, a child, a husband or a wife.

    Each family gets one parent more, whom nobody knows and who stands under the number of the family. So brothers and sisters show something
    about each other when the tree does not name their parents.
    """
    links: dict[str, list[_Link]] = defaultdict(list)
    for family in tree.families.values():
        parents = dict(tree.parents_in(family))
        for pid, role in (*parents.items(), (family.id, "father")):
            for cid in family.children:
                if cid in tree.people:
                    links[pid].append((cid, _YEARS_TO_CHILD[role], family.id))
                    links[cid].append((pid, _YEARS_TO_PARENT[role], family.id))
        for a, b in permutations(parents, 2):
            links[a].append((b, _YEARS_TO_PARTNER, family.id))
    return links


def _spread(days: dict[str, int], start: Iterable[str], links: dict[str, list[_Link]], offer: Callable[[str, int, _Years], int | None]) -> set[str]:
    """Carries the days from relative to relative, beginning with the people of `start`. Returns everybody whose day was passed on.

    `offer(pid, day, years)`: what this person gets from a relative with that day, or None.
    """
    queue, told, rounds = deque(start), set(), Counter()
    while queue:
        pid = queue.popleft()
        told.add(pid)
        for other, years, _ in links[pid]:
            if rounds[other] < 40 and (day := offer(other, days[pid], years)) is not None:  # a loop in the tree must not run for ever
                days[other] = day
                rounds[other] += 1
                queue.append(other)
    return told


def latest_births(facts: Facts) -> _Births:
    """The latest day on which each person can have been born, from own dates and from relatives.

    One wrong link to a man who died in 1740 must not make somebody dead who married in 1970, nor a brother of that person without any date.
    So the first round asks how early each person can have been born by the recent dates around, and what is far older than that is not believed.
    Recent are the dates of people who may be living, and of those whose children may be, although they had them young.
    """
    own, cutoff, links = facts.own_dates, facts.first_living_day, _links(facts.tree)
    unknown, recent = facts.tree.families.keys(), _after(cutoff, -_YEARS_TO_CHILD["father"][1])
    doubted: set[str] = set()
    while True:  # an own date that is not believed no longer stands in the way of what the relatives show. So it may take more than one round
        earliest = {pid: gm.OPEN_LOW if pid in doubted else dates.usual for pid, dates in own.items()} | dict.fromkeys(unknown, gm.OPEN_LOW)

        def raised(pid: str, day: int, years: _Years) -> int | None:
            return new if earliest[pid] < (new := _after(day, years[1])) and (pid in doubted or pid not in own or new <= own[pid].high) else None

        by_family: dict[str, dict[str, int]] = defaultdict(dict)  # person -> family -> born on this day at the earliest, by the relatives in that family
        for pid in _spread(earliest, [pid for pid, dates in own.items() if earliest[pid] > gm.OPEN_LOW and dates.high >= recent], links, raised):
            for other, years, family in links[pid]:
                by_family[other][family] = max(by_family[other].get(family, gm.OPEN_LOW), _after(earliest[pid], years[0]))
        by_others = defaultdict(lambda: gm.OPEN_LOW, {pid: max(days.values()) for pid, days in by_family.items()})
        alone = _unsupported(facts, by_others, by_family, links)
        before = len(doubted)
        doubted |= {pid for pid in alone if own[pid].high < min(cutoff, by_others[pid])}
        if len(doubted) == before:
            break
    deaths = {pid for pid in alone if own[pid].end_doubted or own[pid].end < by_others[pid]}
    latest = {pid: gm.OPEN_HIGH if pid in doubted else dates.high for pid, dates in own.items()} | dict.fromkeys(unknown, gm.OPEN_HIGH)
    not_believed = doubted | deaths

    def lowered(pid: str, day: int, years: _Years) -> int | None:
        if (new := _after(day, years[3])) >= latest[pid]:
            return None
        if _after(day, years[2]) < (by_others if pid in doubted else earliest)[pid]:
            not_believed.update([pid] if new < cutoff else [])
            return None
        return new

    _spread(latest, [pid for pid, day in latest.items() if day < gm.OPEN_HIGH], links, lowered)
    return _Births({pid: latest[pid] for pid in own}, not_believed, deaths)


def _unsupported(facts: Facts, by_others: dict[str, int], by_family: dict[str, dict[str, int]], links: dict[str, list[_Link]]) -> set[str]:
    """People with one old fact that somebody near contradicts, or another own date, and with nothing else that is as old.

    A mother "born in 1850" with a child of 1975: if her date is the wrong one, she may be living. But a mother with a husband of 1845 got a wrong child.
    What comes from one family is one fact: a wedding of 1742, with the husband and the children of it, all hangs on the link to that family.
    When another family shows that the person was born in 1954 at the earliest, this one link can be the mistake.
    """
    own = facts.own_dates
    found = {pid for pid, dates in own.items() if min(dates.high, dates.end) < by_others[pid] or dates.end_doubted}
    old = {pid: _old_facts(facts, pid, max(by_others[pid], own[pid].usual)) for pid in found}
    found = {pid for pid in found if len(old[pid]) < 2}
    if not found:
        return found
    shown_by: dict[str, list[tuple[str, int, str]]] = defaultdict(list)  # person -> (relative, years, family): born at most so many years after that relative
    for one, near in links.items():
        for other, years, family in near:
            shown_by[other].append((one, years[3], family))

    def one_mistake(pid: str) -> bool:
        families = {family for family in {family for *_, family in shown_by[pid]} if _has_old_relatives(facts, pid, family, shown_by)}
        if len(old[pid] | families) > 1:
            return False
        return not families or any(day > own[pid].high for family, day in by_family[pid].items() if family not in families)

    return {pid for pid in found if one_mistake(pid)}


def _old_facts(facts: Facts, pid: str, day: int) -> set[str]:
    """Which independent facts of the person were over before that day: the birth, the death, other events, and the families with a wedding?"""
    kinds = dict.fromkeys(("BIRT", "BAPM", "CHR"), "birth") | dict.fromkeys(_END, "death")
    old = {kinds.get(e.tag, e.tag) for e in facts.tree.people[pid].events if e.date and e.date.known and e.date.high < day}
    return old | {family.id for family in facts.marriages[pid] for e in family.events if e.date and e.date.known and e.date.high < day}


def _has_old_relatives(facts: Facts, pid: str, family: str, shown_by: dict[str, list[tuple[str, int, str]]]) -> bool:
    """Do the dates of somebody in this family, or behind it, show too that the person was born more than 110 years ago? The way goes through people without dates."""
    own, cutoff, seen = facts.own_dates, facts.first_living_day, {pid}
    weddings = {one.id for one in facts.marriages[pid]}
    row = [(other, years) for other, years, where in shown_by[pid] if where == family]
    for _ in range(STEPS):
        seen |= {other for other, _ in row}
        for other, years in row:  # the wedding of two people is one fact, so it does not count twice
            if other in own and _after(own[other].high, years) < cutoff and not _old_facts(facts, other, cutoff) <= weddings:
                return True
        row = [(other, years) for other, years in row if other not in own or own[other].high == gm.OPEN_HIGH]
        row = [(other, years + more) for one, years in row for other, more, _ in shown_by[one] if other not in seen]
    return False


def shown_dead(person: gm.Person, today: int) -> bool:
    """A death, a burial or a probate with a date, place, source or note. "Dead: yes" and "buried: yes" are only what somebody once ticked, "after 1990" is
    only a last sign of life, "place: living" is none, and a day that has yet to come is a slip."""
    return any(e.tag in _END and e.asserted and not e.bare and not (e.date and e.date.known and e.date.low > today) for e in person.events)


def possibly_living(facts: Facts) -> dict[str, str]:
    """Person ID -> why the person may be alive. Without any date at all, assume alive."""
    births, cutoff, own = facts.births, facts.first_living_day, facts.own_dates
    no_death = "no death with a date, place or source"
    wrong = f"so one date or one link is wrong. Without that date, this person may have been born less than {LIVING_YEARS} years ago"
    out = {}
    for pid, day in births.latest.items():
        person, birth, doubted = facts.tree.people[pid], facts.tree.people[pid].born_or_baptized(), pid in births.not_believed
        ticked = person.has(*_END)
        if shown_dead(person, facts.today) and pid not in births.deaths_not_believed or day < cutoff or ticked and day == gm.OPEN_HIGH and own[pid].seen < cutoff and not doubted:
            continue
        if pid in births.deaths_not_believed:
            out[pid] = f"the death doesn't fit later dates of this person or of the family, {wrong}"
        elif birth and birth.known and birth.high < own[pid].low:
            out[pid] = f"{no_death}, and a date of the last {LIVING_YEARS} years that doesn't fit the birth, so one of them is wrong"
        elif own[pid].high < cutoff:
            out[pid] = f"{no_death}, and the own date is far too old for the family, {wrong}"
        elif doubted and max(own[pid].low, own[pid].seen) >= cutoff:
            what = "the own date born" if birth and birth.known and birth.low >= cutoff else "an own date alive"
            out[pid] = f"by {what} less than {LIVING_YEARS} years ago, and {no_death}. A relative or another date is far too old for that, so one of them is wrong"
        elif doubted:
            out[pid] = f"{no_death}, and the dates in this family contradict each other. By the later ones, born less than {LIVING_YEARS} years ago"
        elif ticked:
            what = "born" if day < gm.OPEN_HIGH else "alive"
            out[pid] = f"only \"dead: yes\" or \"after\", without a date, place or source of the death, and {what} less than {LIVING_YEARS} years ago"
        elif day == gm.OPEN_HIGH:
            dated = birth and birth.known or own[pid].seen > gm.OPEN_LOW
            out[pid] = f"no death, and no date shows a birth more than {LIVING_YEARS} years ago" if dated else "no death and no date at all, for this person or any relative"
        elif birth:
            out[pid] = f"no death recorded and born less than {LIVING_YEARS} years ago"
        else:
            out[pid] = f"no death and no birth date, and this person or a relative lived less than {LIVING_YEARS} years ago"
    return out


def dates_disagree(reason: str) -> bool:
    """Is that why somebody may be living?"""
    return "is wrong" in reason or "contradict each other" in reason


def maybe_living(facts: Facts) -> Iterator[Finding]:
    """Where dates contradict each other, somebody should look: one of them is wrong."""
    for pid, reason in facts.living.items():
        wrong = dates_disagree(reason)
        yield Finding("maybe-living", "review" if wrong else "advice", 65 if wrong else 35, [pid], [], f"{pid} may be living: {reason}.", [])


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
        event_order, "A person cannot be baptized before birth or marry after death. One date belongs to somebody else or has a wrong digit.",
        f"{_ACT} for both events and compare year, month and names."),
    "birth-baptism-year": Test(
        birth_baptism, "Babies were baptized within days. The same day and month in another year is a copying slip.",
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
    "one-person-other-parents": Test(
        one_person_other_parents, "One person stands on two cards, and each card has other parents. One of the links is wrong.",
        f"{_ACT} for that day and take both parents from it. Correct the wrong link before you join the cards."),
    "one-day-two-lives": Test(
        one_day_two_lives, "Two people of one name rarely die or are born on one day. One date was probably copied to a namesake, or one card has a wrong date.",
        f"{_ACT} for that day. The age, the husband or wife and the village show which card it belongs to."),
    "copies-differ": Test(
        copies_differ, "One person stands on two cards. A date was corrected on one of them only, or typed with a slip.",
        f"{_ACT}, then correct every card of this person."),
    "one-wedding-two-partners": Test(
        one_wedding_two_partners, "The day of one wedding was probably copied to another couple with a husband or wife of the same name.",
        f"{_ACT} for the wedding. Keep the day only on the couple that it names."),
    "name-and-sex": Test(
        name_and_sex, "One wrong click, or husband and wife changed places when they were typed. Then every child has a father who is the mother.",
        f"{_ACT}. Correct the sex and the place in the family, or the name."),
    "own-ancestor": Test(
        own_ancestor, "The links between parents and children go round in a circle. One of them is certainly wrong: often two people of one name are mixed up, such as a grandfather and a grandson.",
        "Read the baptism of each person in the circle. Undo the link that no act proves."),
    "undated-between": Test(
        undated_between, "Two dates contradict each other, and no other test sees it, because somebody between them has no birth date, or a wedding has no date: a husband died before his wife was born. One date or one link is wrong.",
        "Look for the baptism or the wedding of the people without a date. It shows which link breaks. Then check the two dates in their acts."),
    "generation-gap": Test(
        generation_gap, "Too few years between two weddings show a wrong date or other parents. Too many can hide a person of the same name in between.",
        "Read the wedding of the child: which parents does it name? Then read the wedding of those parents."),
    "birth-from-baptism": Test(
        birth_from_baptism, "The day of the baptism was entered as the day of birth.",
        f"{_ACT}: it usually gives the day of birth. Keep the birth only if the act names one day for both."),
    "title-date": Test(
        title_date, "One of the two dates has a slip, or the source belongs to a namesake.",
        f"{_ACT} that the title names and compare day, month and year."),
    "number-and-name": Test(
        number_and_name, "A wrong number leads the next reader to the wrong person. After a join, old numbers and old names stay behind in the notes.",
        "Look up the number and the name in the tree. Correct the text, not the record."),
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
    "given-up-date": Test(
        given_up_date, "Somebody found that the date is wrong and wrote it in the note, but the date stayed. Charts and public trees show the date and not the note.",
        "Read the whole note and look at the family: it can speak of a namesake. If it means this date, replace it or put it on hold. If the act confirms the date, say so in the note."),
    "note-spouse": Test(
        named_relatives, "The text and the link disagree: a wrong spouse, a second marriage that is missing, or a source of a namesake.",
        f"{_ACT} that the note quotes and check for a second marriage."),
    "remarried-too-early": Test(
        spouse_deaths, "Where divorce was not possible, a second marriage proves that the first spouse was dead. Two weddings in little more than a year are rarely those of one person.",
        "Read the second marriage: it names the dead spouse. Then look for the earlier burial."),
    "odd-name": Test(
        odd_name, "Numbers, doubled words and empty names come from typing or import and hide a person from searches. A person called \"Unknown\" gets merged with other unknown people.",
        "Compare the name with the source. Move nicknames and numbers to a note. Remove a placeholder and leave the place empty."),
    "born-before-wedding": Test(
        born_before_wedding, "This can be right. It can also be a wrong year, a second wedding, or children of an earlier wife.",
        "Read the wedding act (\"viúvo\"?) and see which mother the early baptisms name."),
    "late-baptism": Test(
        late_baptism, "Babies were baptized within days or weeks. A long wait often means that one date is wrong or belongs to another child.",
        f"{_ACT}: it usually gives the day of birth. If an adult was baptized, say so in a note, and this line is gone."),
    "same-name-children": Test(
        same_name_children, "Parents used a name again when a child died, and sometimes while it lived. The grown person can be either child.",
        "Look for the burial of the elder child, and for an age in the wedding or burial of the grown person. Until then write: parents proved, birth date not."),
    "relative-word-in-name": Test(
        relative_word_in_name, "Words such as \"aunt\" or \"8th great-grandfather\" come from somebody else's tree. They are no part of the name and hide a person from searches.",
        "Move the word to a note, and say whose relative is meant."),
    "junk-in-field": Test(
        junk_in_field, "A file name or a page number in the place of a birth or in the cause of a death is a source in the wrong line.",
        "Move it to a source of the same event."),
    "kin-couple": Test(
        kin_couple, "A wrong parent link, or two couples of one name that were joined, often makes husband and wife cousins.",
        "Read the wedding act: does it name a dispensation and a degree? If not, read every baptism and wedding between the couple and the common ancestor."),
    "source-twice": Test(
        source_twice, "The same act was entered as a source again. A later correction then reaches only one of them.",
        "Open both pages. If it is one act, keep the better title, move the citations and delete the other source."),
    "unconnected": Test(
        unconnected, "A person without any link is left over from a merge, or waits for research.", "Link the person with a source, or note why the record stays."),
    COMPARE: Test(
        lambda facts: (), "Something in these records is equal, or close together, and one of them may be living. What it is would give that person away, so it isn't said here.",
        "Open these records side by side in your own tree: names, birth, baptism, wedding, death and parents. Is it one person twice, or a copied date? Keep the answer out of reports for others."),
    "maybe-living": Test(
        maybe_living, "Names and dates of living people must never be published.",
        "Find a death record, or keep the person private. Where dates contradict each other, first look for the wrong date or the wrong link."),
    "birth-is-baptism": Test(
        birth_baptism, "Often the date of the baptism was typed in both fields. It is right when a weak baby was baptized at once, and where that was the custom.",
        f"{_ACT}: it usually says \"nasceu a\" (born on) with an earlier day. If it names no day of birth, keep the baptism of 5 JUN 1730, and enter the birth as BEF 6 JUN 1730. "
        "If it says that both were on one day, write into a note: born and baptized the same day."),
    "loose-limit": Test(
        loose_limit, "The limit was worked out from an older find. Since then a baptism, a wedding or a child came into the tree that gives a closer one.",
        "First make sure that the record is theirs, because one wrong child moves a limit by a hundred years. Begin with the youngest people, and run the test again afterward. "
        "A bride was at least 12, a groom 14, a mother 13. A mother was alive when her child was born, but a father may have died nine months before. "
        "Write down which record gives the limit, and correct the copies on websites too."),
}
LEVELS = ("error", "review", "advice")

# How many findings of each kind led to a correction in one real tree: an import of 14,322 people, compared with the same
# tree after seven weeks of work in the registers. (level, found, corrected). The true share is higher: some still wait.
# Two levels have moved since. Births over more than 30 years were errors then, and now it takes 39. A parent and a child who died on one day were an error, too.
MEASURED: dict[str, tuple[tuple[str, int, int], ...]] = {
    "exchanged-deaths": (("error", 1, 1),),
    "event-order": (("error", 120, 119), ("review", 8, 8)),
    "birth-baptism-year": (("review", 4, 2),),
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
# Younger tests were judged by reading the cards of the same tree, without a look at the pages. (level, looked at, really wrong).
JUDGED: dict[str, tuple[tuple[str, int, int], ...]] = {
    "one-person-other-parents": (("review", 19, 19),),
    "one-day-two-lives": (("review", 14, 14),),
    "copies-differ": (("review", 20, 20),),
    "one-wedding-two-partners": (("review", 25, 23),),
    "name-and-sex": (("review", 18, 16),),
    "number-and-name": (("review", 11, 11),),
    "birth-from-baptism": (("review", 10, 8),),
    "title-date": (("review", 11, 7),),
    "generation-gap": (("review", 17, 10), ("advice", 10, 2)),
    "kin-couple": (("advice", 7, 2),),
    "relative-word-in-name": (("advice", 6, 6),),
    "junk-in-field": (("advice", 2, 2),),
    "source-twice": (("advice", 34, 34),),
    "given-up-date": (("review", 6, 4),),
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
    """How often findings of this kind led to a correction, or were judged to be wrong, in the measured tree."""
    parts = [f"{wrong} of {found}{'' if level else f' ({name})'}" for name, found, wrong in (*MEASURED.get(test, ()), *JUDGED.get(test, ())) if level in ("", name)]
    how = "wrong, judged by the cards alone" if test in JUDGED else "later corrected"
    return f"In one real tree {', '.join(parts)} of these were {how}." if parts else ""
