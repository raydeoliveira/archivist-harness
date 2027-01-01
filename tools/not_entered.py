#!/usr/bin/env python3
"""Which facts of your reports are not in the tree yet? `archivist not-entered --gedcom TREE.ged [REPORT.md ...]`

A fact that stands only in a report helps nobody. End every report with this table, one line for each fact:

    | Record | Name | Fact | Date or name | Source | State |
    |---|---|---|---|---|---|
    | @I1@ | Rosa Papoila | baptism | 4 AUG 1647 | CNT14/3, picture 12, second act | enter |
    | @I1@ | Rosa Papoila | father | Bras Papoila | the same act | wait: a second look |

Record: the number in the tree, or "new". Fact: birth, baptism, wedding, death, burial, father, mother, husband or wife,
or name where the tree has a wrong one or none.
State: enter, "wait: WHY" or "rejected: WHY". `archivist not-entered --table` prints the empty table.
For a wedding both names stand in the column Name. A fact that does not fit the life in the tree, such as a death before the baptism, comes first in the answer.
The command compares dates and names with the tree. It never says whether a fact is right, and it cannot check free text: in 7,526
real reports, a search for a record number and a date in one line found 11 of 20 facts that were missing, among 970 lines.
Every line of the table is counted. A line that nobody can read, or whose state is unclear, is named and never left out.
Exit code 0: nothing to look at. 1: something is missing, differs or cannot be read. 2: nothing could be compared.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date
import json
from pathlib import Path
import re
import sys
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import acts_index as ai  # noqa: E402
import acts_match as am  # noqa: E402
import gedcom_model as gm  # noqa: E402
import harness_io as hio  # noqa: E402
import readback as rb  # noqa: E402
import text_facts as tf  # noqa: E402
import tree_rules as tr  # noqa: E402

NOTHING = "Nothing was compared."
NEEDED = {"record": "Record", "fact": "Fact", "value": "Date or name"}
_COLUMNS = {"date": "value", "date or name": "value", "date name": "value", "name or date": "value", "status": "state", "names": "name"}
TABLE = """## Facts for the tree

<!-- One line for each fact. Record: @I1@, or new. A new person needs a line for a relative, too. Fact: birth, baptism, wedding, death, burial, father, mother, husband or wife.
Or name, where the tree has a wrong name or none.
Date or name: 4 AUG 1647, or BEF 5 MAR 1676, or BET 1720 AND 1729 when the last figure is torn. For a relative or a name: the name.
Wedding: the number of one of the two, both names in the column Name (Rosa Papoila and Tomé Melro), the day in the column Date or name.
State: enter when the record says it plainly and it is clear who is meant, or wait: WHY, or rejected: WHY.
Compare with the tree: archivist not-entered REPORT --gedcom TREE -->

| Record | Name | Fact | Date or name | Source | State |
|---|---|---|---|---|---|
"""
KINDS = rb.EVENTS | {"wedding": rb.WEDDING}
KIN = {
    "father": ("father",), "pai": ("father",), "mother": ("mother",), "mae": ("mother",), "parents": ("father", "mother"), "pais": ("father", "mother"),
    **dict.fromkeys(("husband", "wife", "spouse", "partner", "marido", "mulher", "esposa", "conjuge"), ("husband or wife",)),
}
# Words that text_facts does not know: the tags of a GEDCOM file, and plain Portuguese and Spanish.
_FACTS = {
    "birt": "birth", "bapm": "baptism", "chr": "baptism", "marr": "wedding", "casou": "wedding", "casaram": "wedding", "boda": "wedding", "deat": "death", "morte": "death", "morreu": "death", "muerte": "death",
    "buri": "burial", "crem": "burial", "enterro": "burial", "enterrado": "burial", "enterrada": "burial",
}
ENDINGS = {".md", ".markdown", ".txt"}
HIDDEN = "a date that this answer hides"
# What the comparison of one fact can say, the best first.
WAYS = {
    "there": "", "found": "The tree has it for {there}.", "other last name": "The tree has {there}. That is another last name. One person, or two?",
    "other first name": "The tree has {there}. That is another first name. One person, or two?",
    "another record": "The tree has {there}. The report names another record. One person with two cards, or two people?",
    "no name": "The tree has only a card without a name for this: {there}. Write the name there.", "other spelling": "The tree spells it in another way: {there}.", "less exact": "The tree has only {there}.", "other limits": "The tree has {there}. Both can be true at once.",
    "other day": "In the tree this day stands as the {there}.", "on hold": "The tree has a date on hold: {there}.",
    "in words": "The tree has a date in words that nobody can compare: {there}. Look at it yourself.",
    "limit as day": "The tree has {there}. In the report this day is only a limit, and the event was on another day.",
    "missing": "The tree has no date for it.", "no relative": "The tree has no {there} for this person.",
    "unsure": "The tree has {there}. The report itself marks its date as uncertain.",
    "another wedding": "The tree has a wedding of {there}. This is a second wedding, or one of the two dates is wrong.",
    "another partner": "The tree has {there}. This is another marriage, or one of the two is wrong.",
    "contradicts": "The tree has {there}. One of the two is wrong, or they are two people.",
    "not found": "This new person is not in the tree.", "no day": "A new person is looked up by name and exact day, and this line has no exact day. Entered already? Then write the record number in place of \"new\".",
    "same day": "On this day the tree has {there}. One person, or two?",
    "other name": "In the tree this record is {there}. Record numbers change with every export.", "no record": "The tree has no such record.",
    "unreadable": "{there}",
    "not compared": "Only these facts are compared: birth, baptism, wedding, death, burial, father, mother, husband, wife, name. For a child, write a line with the child as the record.",
}
_RANK = {way: number for number, way in enumerate(WAYS)}
NO_RECORD = "The record is missing. Write a number such as @I1@, or the word new."
A_DATE = "Write 4 AUG 1647, BEF 5 MAR 1676, AFT 1700 or BET 2 MAY 1682 AND 10 MAY 1682."
A_WEDDING = "For a wedding write both names into the column Name, for example Rosa Papoila and Tomé Melro, and the day into the column \"Date or name\", for example 7 FEB 1672."
KEPT_BACK = "This line also names somebody who may be living. Those words are left out here: read them in the report."
WHY_HIDDEN = "\"possibly living\": neither the tree nor the table shows a death, or a date more than 110 years ago. So the name is left out here. For a new person one line with an old date is enough."
_LIFE = ("birth", "baptism", "wedding", "death", "burial")
# A new person, or a couple, whom no line of the report connects with anybody.
ALONE = "Where does this person belong? Add a line for the father, mother, husband or wife."
COUPLE_ALONE = "Where does this couple belong? Write the number of the one who is in the tree, or add a line for a parent."

_LEAD = re.compile(r"^[\s>]*(?:[-*+]\s+(?=\|))?")
_PIPE = re.compile(r"(?<!\\)\|")
_RULER = re.compile(r"^(?=.*-)(?=.*\|)[\s|:-]+$")
# The state of a line, by its first words. "Not entered" is no rejection, and "do not enter" is no wish to enter.
_STATES = tuple((state, re.compile(words, re.IGNORECASE)) for state, words in (
    ("rejected", r"reject|withdrawn|refut|disprov|wrong|false\b|exclud|(?:do not|don.?t|never|must not|should not|not to(?: be)?) enter(?:ed)?\b(?<!never entered)"),
    ("enter", r"enter|(?:not|never)(?: yet)?(?: been)? (?:entered|in the tree|done)\b|in the tree\b|to (?:be )?enter|still to |missing\b|done\b|yes\b|ready\b|proven\b|confirmed\b|accepted\b"),
    ("wait", r"wait|open\b|(?:on )?hold\b|held\b|maybe|perhaps|probab|possib|likely|later\b|needs?\b|pending|un(?:certain|sure|clear|proven|confirmed)|doubt|disputed|candidate|lead\b"
             r"|not (?:yet )?(?:proven|certain|sure|clear|confirmed|checked|verified|read)\b|\?"),
))
# Between two partners. The second kind also stands inside a surname: Figueiredo e Cunha.
_BOTH = re.compile(r"\s+(?:and|with|x|X|×|oo|∞|&|\+)\s+"), re.compile(r"\s+(?:e|com|y|con|et|avec|und|mit)\s+")
_NEW = re.compile(r"new\b", re.IGNORECASE)
_NAME = re.compile(r"\W*(?:full |right |correct )?(?:name|nome|nombre)(?: completo)?\W*", re.IGNORECASE)
_NUMBER = re.compile(r"@([^@\s]+)@|\b([A-Za-z]*\d+)\b")
_ASIDE = re.compile(r"\s*\([^)]*\)")
# "Bras Melro, twin of Zita": what follows is about somebody else.
_SOMEBODY_ELSE = re.compile(r"[;(\[]|\b(?:of|from|son|daughter|child|twin|brother|sister|wife|husband|widow|widower|mother|father|"
                            r"filh[oa]|g[eé]me[oa]|irm[aã]o?|mulher|marido|vi[uú]v[oa]|m[aã]e|pai)\b", re.IGNORECASE)
_OTHER_PERSON = re.compile(r"\b(?:son|daughter|child|children|twin|brother|sister|godfather|godmother|godparents?|sponsors?|witness(?:es)?|padrinhos?|madrinha|testemunhas?|filh[oa]s?|irm[aã]os?|net[oa]s?)\b", re.IGNORECASE)
_RELATIVE_OF = re.compile(r"\s*(?:the\s+)?(\w+)\s+(?:of|de|do|da)\s+(@[^@\s]+@)\s*$", re.IGNORECASE)
_LIVING = re.compile(r"\b(?:living|alive|viv[oa]s?)\b", re.IGNORECASE)
_FIGURES = re.compile(r"\s*\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{3,4}\s*")
_TORN = re.compile(r"(?<!\d)\d{1,3}(?:[?_xX*…]|\.\.)|\d\[|\]\d|\[\d")
# "14 JAN 172[torn]", "164?" and "16__": the figures of the year that are left.
_LEFT_OF_THE_YEAR = re.compile(r"(?<!\d)(?:(1\d\d|20\d)(?:\[[^\]]*\]|[?_xX*….]+)|(1[5-9]|20)(?:\[[^\]]*\]|[?_xX*….]{2,}))\W*$")
_DOUBT = re.compile(r"\?|^\s*(?:abt|about|around|ca|c|circa|cerca de|est|cal|probably|perhaps)\b\.?", re.IGNORECASE)


@dataclass(slots=True)
class Row:
    """One line of the table in a report. `fault` says why nobody can read it."""

    report: str
    line: int
    cells: dict[str, str]
    fault: str = ""

    def __getitem__(self, column: str) -> str:
        return self.cells.get(column, "")

    @property
    def state(self) -> str:
        """enter, wait, rejected or unclear. An empty cell means enter."""
        text = re.sub(r"^[^\w?]+", "", self["state"])
        found = next((state for state, words in _STATES if words.match(text)), "unclear") if text else "enter"
        # "enter?" and "~~enter~~ rejected" say two things at once.
        return "unclear" if found == "enter" and re.search(r"\?|\b(?:now|but|~+) *(?:rejected|wait)|~", text) else found


# --------------------------------------------------------------------------------------
# The reports
# --------------------------------------------------------------------------------------

def _cells(line: str) -> list[str]:
    inner = re.sub(r"^\||(?<!\\)\|$", "", line)
    return [re.sub(r"[`*]", "", cell).replace("\\|", "|").strip() for cell in _PIPE.split(inner)]


def _turned(cells: dict[str, str]) -> dict[str, str]:
    """"new | Bras Papoila | father of @I1@" says: the father of @I1@ is Bras Papoila."""
    found = _RELATIVE_OF.match(cells["fact"])
    if not found or len(KIN.get(gm.strip_accents(found[1]).lower(), ())) != 1:
        return cells
    number = "" if _NEW.match(cells["record"]) else cells["record"]
    return cells | {"record": found[2], "name": "", "fact": found[1], "value": f"{number} {cells.get('name', '')}".strip()}


def _column(cell: str) -> str:
    name = " ".join(re.findall(r"[a-z]+", gm.strip_accents(cell).lower()))
    return _COLUMNS.get(name, name)


def rows_of(text: str, report: str) -> list[Row] | None:
    """The lines of all tables with the columns Record, Fact and Date or name. None when the text has no such table.

    People and models forget a | at the end, leave a blank line, or copy the form with its ```. So all of that is read.
    """
    found, columns = None, []
    lines = [_LEAD.sub("", line).rstrip() for line in text.splitlines()]
    for number, line in enumerate(lines, 1):
        cells = _cells(line) if _PIPE.search(line) else []
        names = [_column(cell) for cell in cells]
        if NEEDED.keys() <= set(names):
            columns, found = names, found or []
        elif _RULER.match(line):
            continue
        elif cells and number < len(lines) and _RULER.match(lines[number]):
            columns = []  # the head of another table
        elif columns and (line.startswith("|") or len(cells) >= len(NEEDED)):
            fault = "" if len(cells) <= len(columns) else f"This line has {len(cells)} cells, and the table has {len(columns)} columns. Write a | inside a cell as \\|."
            named = dict.fromkeys(NEEDED, "") | dict(zip(columns, cells))
            found += [Row(report, number, named if fault else _turned(named), fault)] if any(cells) else []
        elif line:
            columns = []
    return found


def _missing_column(text: str) -> str:
    """For the refusal: a table that lacks only one of the three columns."""
    for number, line in enumerate(text.splitlines(), 1):
        names = {_column(cell) for cell in _cells(_LEAD.sub("", line).rstrip())} if _PIPE.search(line) else set()
        if len(left := NEEDED.keys() - names) == 1 and "record" in names:
            return f" The table in line {number} has no column {NEEDED[left.pop()]}."
    return ""


def _files(paths: Iterable[Path]) -> Iterator[Path]:
    for path in paths:
        if path.is_dir():
            yield from sorted(file for file in path.rglob("*") if file.suffix.lower() in ENDINGS and file.is_file())
        else:
            yield path


@dataclass(slots=True)
class Reports:
    """The lines of all reports, and which reports have a table, have none, or cannot be read."""

    rows: list[Row] = field(default_factory=list)
    with_table: list[str] = field(default_factory=list)
    without: list[str] = field(default_factory=list)
    broken: dict[str, str] = field(default_factory=dict)


def read_reports(paths: Iterable[Path]) -> Reports:
    out = Reports()
    for path in dict.fromkeys(_files(paths)):
        try:
            found = rows_of(hio.read_text_verified(path), str(path))
        except UnicodeDecodeError as error:
            out.broken[str(path)] = str(error)
            continue
        (out.without if found is None else out.with_table).append(str(path))
        out.rows += found or []
    return out


# --------------------------------------------------------------------------------------
# Dates and names
# --------------------------------------------------------------------------------------

def _cannot(why: str, plain: str = "") -> dict[str, Any]:
    """Nobody can compare this line. `plain` says why without a word of the report: it is for people who may be living."""
    return {"way": "unreadable", "there": why, "plain": plain or why}


def _torn_limits(text: str) -> str:
    """BET 1720 AND 1729 for "14 JAN 172[torn]", or nothing when too little is left."""
    found = _LEFT_OF_THE_YEAR.search(text)
    left = (found[1] or found[2]) if found else ""
    return f"BET {left.ljust(4, '0')} AND {left.ljust(4, '9')}" if left else ""


def _wanted(text: str, wedding: bool = False) -> tuple[gm.DateValue, bool, dict[str, Any] | None]:
    """(the date in the report, the report is not sure of this day, why nobody can compare it)"""
    text = _ASIDE.sub("", text).strip()
    value, how = gm.parse_date(text), A_WEDDING if wedding else A_DATE
    if not text:
        return value, False, _cannot(f"The date is missing. {how}")
    if _TORN.search(text):
        limits, example = _torn_limits(text), "Write its limits, for example BET 1640 AND 1649."
        return gm.parse_date(limits), False, _cannot(f"\"{text}\" is not a whole date. {f'Write its limits: {limits}.' if limits else example}", f"The date is not whole. {example}")
    if _FIGURES.fullmatch(text) and value.known and not value.exact:
        what = "nobody can tell the month from the day. Write the month in letters, for example 4 AUG 1647."
        return value, False, _cannot(f"In \"{text}\" {what}", f"In this date {what}")
    if not value.known:
        return value, False, _cannot(f"The date \"{text}\" cannot be read. {how}", f"The date cannot be read. {how}")
    if value.problem == "no-such-day":
        return value, False, _cannot(f"The calendar has no such day: {text}. Look at the act again.", "The calendar has no such day. Look at the act again.")
    if value.approx and (day := gm.parse_date(_DOUBT.sub("", text))).exact:
        return day, True, None
    return value, value.approx, None


def _way(wanted: gm.DateValue, there: list[gm.DateValue], unsure: bool = False) -> tuple[str, gm.DateValue | None]:
    """How the dates of one event in the tree fit the wanted one. An exact day counts more than "1647" beside it, and an estimate never contradicts anything."""
    found, exact = [], any(value.exact for value in there)
    for value in there:
        if value.exact and (wanted.low <= gm.OPEN_LOW and value.high == wanted.high or wanted.high >= gm.OPEN_HIGH and value.low == wanted.low):
            way = "limit as day"
        elif wanted.low <= value.low and value.high <= wanted.high or wanted.exact and wanted.ymd == value.ymd:
            way = "there"
        elif unsure and value.approx and value.low + value.high == wanted.low + wanted.high:
            way = "there"  # both say "about 14 January 1771"
        elif exact and not value.exact:
            continue
        elif value.approx and not unsure or value.low <= wanted.low and wanted.high <= value.high:
            way = "less exact"
        elif value.high < wanted.low or wanted.high < value.low:
            way = "unsure" if unsure else "contradicts"
        else:
            way = "other limits"
        found.append((way, value))
    return min(found, key=lambda one: (_RANK[one[0]], abs(one[1].low - wanted.low)), default=("missing", None))


def _in_words(owners: Iterable[gm.Person | gm.Family], kind: str) -> str:
    """A date such as "(on the feast of Saint John, 1740)": nobody can compare it, but it is there."""
    return next((event.date.raw for owner in owners for event in owner.events if event.tag in KINDS[kind] and event.date and not event.date.known and event.date.raw.strip()), "")


def _kinds(fact: str) -> list[str]:
    """The events that the column Fact names, in the order of a life."""
    words = re.findall(r"[a-z]+", gm.strip_accents(fact).lower())
    return sorted({*tf.kinds_of_act(fact), *(_FACTS[word] for word in words if word in _FACTS)}, key=[*KINDS].index)


def _roles(fact: str) -> list[str]:
    """The relatives that the column Fact names. "Parents" are two."""
    return [*dict.fromkeys(role for word in re.findall(r"[a-z]+", gm.strip_accents(fact).lower()) for role in KIN.get(word, ()))]


def _dates(owners: Iterable[gm.Person | gm.Family], kind: str, held: bool = False) -> list[gm.DateValue]:
    values = (event.held if held else event.date for owner in owners for event in owner.events if event.tag in KINDS[kind])
    return [value for value in values if value and value.known]


def _best_way(wanted: gm.DateValue, owners: Iterable[gm.Person | gm.Family], kind: str, unsure: bool = False) -> tuple[str, gm.DateValue | None]:
    """The same for a person with several marriages: the one that fits best, and of two that fit alike the nearest."""
    found = [_way(wanted, dates, unsure) for owner in owners if (dates := _dates([owner], kind))]
    return min(found, key=lambda one: (_RANK[one[0]], abs(one[1].low - wanted.low)), default=("missing", None))


def _parts(text: str) -> list[str]:
    """"Rosa Papoila and Tomé Melro" in two parts. In "Rosa de Figueiredo e Cunha e Tomé Melro" the lonely Cunha belongs to Rosa."""
    parts = next((found for words in _BOTH if len(found := words.split(text)) > 1), [text])
    while len(parts) > 2 and (lonely := next((n for n, part in enumerate(parts) if n and len(part.split()) == 1), 0)):
        parts[lonely - 1:lonely + 1] = [f"{parts[lonely - 1]} e {parts[lonely]}"]
    return parts


def _names_in(cell: str, couple: bool = False) -> list[gm.NameKey]:
    """The person of a line, or both partners. "Bras Melro, son of Tomé Melro and Zita Pinto" is Bras alone.

    `couple`: the line is about a wedding. Then "Tomé Melro, Zita Cotovia" are two people, but "Papoila, Rosa" is one.
    """
    own = _SOMEBODY_ELSE.split(_ASIDE.sub("", cell))[0]
    parts, by_comma = _parts(own), own.strip(" ,").split(",")
    if couple and len(parts) == 1 and len(by_comma) == 2 and all(len(part.split()) > 1 for part in by_comma):
        parts = by_comma
    return [key for part in parts if (key := gm.name_key(part.strip(" ,"))).first]


def _given(raw: str) -> tuple[str, ...]:
    """The first names of a person in the tree. Rosa is not one of Tomé Rosa."""
    slash = "/" in raw
    words = gm.name_key(gm.name_parts(raw)[0] if slash else raw).words
    return words if slash or len(words) < 2 else words[:-1]


def _said(key: gm.NameKey) -> tuple[str, ...]:
    """The words that name somebody: none in "Pai incógnito" or "N. N.", and only Silva in "Unknown /Silva/"."""
    return () if key.nobody and key.first not in gm.UNKNOWN_WORDS else tuple(word for word in key.words if word not in gm.UNKNOWN_WORDS)


def _nameless(person: gm.Person) -> bool:
    return not any(_said(gm.name_key(raw)) for raw in person.names)


def _fits(key: gm.NameKey, person: gm.Person) -> str:
    """How a name in a report fits a person in the tree, as one of the WAYS, or "" for somebody else. A report without a name contradicts nobody."""
    if not (ours := _said(key)):
        return "there"
    if _nameless(person):
        return "no name"
    ways = set()
    for raw in person.names:
        there = gm.name_key(raw)
        if not (theirs := _said(there)):
            continue
        if ours[0] != key.first or theirs[0] != there.first:  # one of the two is only a last name
            if ai.surnames_meet(ours, theirs):
                ways.add("there" if all(ai.surnames_meet((word,), theirs) for word in ours) else "less exact")
            continue
        met = not key.rest or not there.rest or ai.surnames_meet(key.rest, (*there.rest, *there.aside))
        letter = min(len(key.first), len(there.first)) == 1
        if am.same_first(key.first, there.first) or letter and met and key.first[0] == there.first[0]:
            shorter = key.rest and not there.rest or len(there.first) == 1 < len(key.first)
            ways.add("other last name" if not met else "less exact" if shorter else "there")
        elif met and key.rest and there.rest and (any(am.same_first(key.first, word) for word in _given(raw)) or any(am.same_first(there.first, word) for word in key.words[:-1])):
            ways.add("other first name")
    return min(ways, key=_RANK.__getitem__, default="")


def _couple_fits(keys: list[gm.NameKey], people: list[gm.Person]) -> str:
    """The same for a couple. Two names in the report must fit two people, in any order. One name must fit one of them."""
    if len(keys) < 2 or len(people) < 2:
        ways = [way for key in keys for person in people if (way := _fits(key, person))]
        return min(ways, key=_RANK.__getitem__, default="")
    pairs = [(_fits(keys[0], people[a]), _fits(keys[1], people[b])) for a, b in ((0, 1), (1, 0))]
    return min((max(pair, key=_RANK.__getitem__) for pair in pairs if all(pair)), key=_RANK.__getitem__, default="")


def _is_meant(key: gm.NameKey, person: gm.Person) -> bool:
    """For a line with a number: can this name be this person? "Papoila, Rosa" is a way to write it, but Manuel Francisco is no Francisco Gomes."""
    turned = gm.name_key(key.raw.partition(",")[2]).first
    return bool(_fits(key, person)) or bool(turned) and any(am.same_first(gm.name_key(raw).first, turned) for raw in person.names)


# --------------------------------------------------------------------------------------
# One line and the tree
# --------------------------------------------------------------------------------------

class Comparison:
    """The tree, and what it has for the lines of the reports."""

    def __init__(self, tree: gm.Tree) -> None:
        self.tree = tree
        self.facts = tr.Facts(tree, gm.day_of(date.today()))
        self._by_day: dict[str, dict[tuple[int, int, int], list[gm.Person | gm.Family]]] = {}
        self._dated: dict[tuple[str, tuple[str, ...]], set[bool]] = {}
        self._related: set[tuple[str, tuple[str, ...]]] = set()

    def _long_ago(self, wanted: gm.DateValue, kinds: Iterable[str]) -> bool:
        """Does this line show that the person is not living: a death, or any day more than 110 years ago?"""
        last = wanted.high if wanted.high < gm.OPEN_HIGH else wanted.low
        return wanted.known and (last <= self.facts.today - int(tr.LIVING_YEARS * gm.YEAR) or bool({"death", "burial"} & set(kinds)))

    def learn(self, rows: Iterable[Row]) -> None:
        """Who is dated in these tables, and who has a relative. The line "new | Zita Melro | father | Bento" has no date, but her wedding stands in the next line."""
        for row in rows:
            if row.fault:
                continue
            if _roles(row["fact"]):
                self._related |= {(row.report, self._plain(key)) for cell in (row["name"], *_parts(row["value"])) for key in _names_in(cell)}
            kinds, wanted = _kinds(row["fact"]), _wanted(row["value"])[0]
            for key in _names_in(row["name"], couple="wedding" in kinds) if kinds and wanted.known else ():
                self._dated.setdefault((row.report, self._plain(key)), set()).add(self._long_ago(wanted, kinds))

    @staticmethod
    def _plain(key: gm.NameKey) -> tuple[str, ...]:
        """"Ana Melro, bride of 1702" and "Ana Melro" are one person within a report. In "Melro, Ana" the comma means something else."""
        words = gm.name_key(key.raw.partition(",")[0]).words
        return words if len(words) > 1 else key.words

    def _dated_long_ago(self, row: Row, keys: list[gm.NameKey]) -> bool:
        """Does every line of this report that dates these people show that they are dead? "Ana Melro (living)" and "Ana Melro, born 1990" are never among them."""
        recent = date.today().year - int(tr.LIVING_YEARS)
        if not keys or _LIVING.search(row["name"]) or any(int(year) >= recent for year in re.findall(r"(?<!\d)\d{4}(?!\d)", row["name"])):
            return False
        return all(self._dated.get((row.report, self._plain(key))) == {True} for key in keys)

    def _on(self, kind: str, day: tuple[int, int, int]) -> list[gm.Person | gm.Family]:
        """The people or couples who have this event on this very day."""
        if kind not in self._by_day:
            index = self._by_day[kind] = {}
            for owner in self.tree.families.values() if kind == "wedding" else self.tree.people.values():
                for value in _dates([owner], kind):
                    if value.exact:
                        index.setdefault(value.ymd, []).append(owner)
        return self._by_day[kind].get(day, [])

    def _people(self, *ids: str) -> list[gm.Person]:
        return [self.tree.people[pid] for pid in ids if pid in self.tree.people]

    def _about(self, record: str) -> list[str]:
        """The person of this number, or both partners of a couple."""
        family = self.tree.families.get(record)
        return [pid for pid in (family.spouses if family else [record]) if pid in self.tree.people]

    def _marriages(self, record: str, keys: list[gm.NameKey]) -> list[gm.Family]:
        """The marriages of a person. When the report names both partners, only those of these two."""
        families = self.facts.marriages[record]
        if len(keys) < 2:
            return families
        ways = [_couple_fits(keys, self._people(*family.spouses)) for family in families]
        best = min(filter(None, ways), key=_RANK.__getitem__, default="")
        return [family for family, way in zip(families, ways) if best and way == best]

    def _event(self, record: str, keys: list[gm.NameKey], kind: str, wanted: gm.DateValue, unsure: bool) -> dict[str, Any]:
        """One date of a person or a couple with a number."""
        a_person = record in self.tree.people
        owners = self._marriages(record, keys) if a_person and kind == "wedding" else [self.tree.people[record] if a_person else self.tree.families[record]]
        if not owners:
            return {"way": "no relative", "there": "marriage with this partner" if len(keys) > 1 else "marriage"}
        way, value = _best_way(wanted, owners, kind, unsure)
        if way == "there" and kind == "wedding" and len(keys) > 1:
            if blank := [person.id for family in owners for person in self._people(*family.spouses) if _nameless(person)]:
                return {"way": "no name", "there": self.facts.show(*blank)}
            if all(len(self._people(*family.spouses)) < 2 for family in owners):
                return {"way": "no relative", "there": "husband or wife in this marriage"}
        other = rb.OTHER_DAY.get(kind)
        if way != "there" and other and wanted.exact and _best_way(wanted, owners, other)[0] == "there":
            return {"way": "other day", "there": other}
        if way == "missing" and (held := _dates(owners, kind, held=True)):
            way, value = "on hold", held[0]
        elif way == "missing" and (words := _in_words(owners, kind)):
            return {"way": "in words", "there": words, "a_date": True}
        if way == "contradicts" and kind == "wedding" and a_person and len(keys) < 2:
            way = "another wedding"
        # A year in the tree can come from the very day that a report rejects.
        return {"way": way, "there": value.raw if value else "", "a_date": True, "its_year": way == "less exact" and value.high - value.low <= 366}

    def _new(self, cell: str, kind: str, wanted: gm.DateValue, unsure: bool) -> dict[str, Any]:
        """A person or couple without a number: is there somebody of this name with this very day?"""
        keys = _names_in(cell, couple=True) if kind == "wedding" else _names_in(cell.partition(",")[0])
        if not keys:
            return _cannot("A new person needs a name.")
        if not wanted.exact:
            return {"way": "no day", "there": ""}
        found = {}
        for owner in self._on(kind, wanted.ymd):
            people = self._about(owner.id)
            if way := _couple_fits(keys, self._people(*people)):
                found.setdefault(way, (owner.id, self.facts.show(*people)))
        for way in ("there", "less exact", "other first name"):
            if way in found:
                return {"way": "found", "there": found[way][1], "found": found[way][0]}
        return {"way": "same day", "there": next(iter(found.values()))[1]} if found else {"way": "not found", "there": ""}

    def _relatives(self, record: str, role: str) -> list[str]:
        """The father, the mother, or the husbands and wives of a person in the tree."""
        if role == "husband or wife":
            return [pid for family in self.facts.marriages[record] for pid in family.spouses if pid != record and pid in self.tree.people]
        return [pid for family in self.facts.homes[record] for pid, part in self.tree.parents_in(family) if part == role]

    def _relative(self, record: str, role: str, text: str) -> dict[str, Any]:
        """One relative: the name in the report against the one in the tree."""
        number = _NUMBER.search(text)
        named = f"@{number[1] or number[2]}@" if number else ""
        if named not in self.tree.people:
            named = ""  # some people are called "Unknown2"
        keys = _names_in((_NUMBER.sub(" ", text) if named or number and number[1] else text).partition(",")[0])
        if not keys and not named:
            unknown = f" The tree has no record {number[0]}." if number else ""
            how = f"Write the name of the {role} into the column \"{NEEDED['value']}\"."
            return _cannot(f"{how}{unknown}", how)
        there = self._relatives(record, role)
        if keys and not _said(keys[0]) and not named:  # "father: unknown" fits a tree that knows nobody either
            known = [person.id for person in self._people(*there) if not _nameless(person)]
            return {"way": "contradicts", "there": self.facts.show(*known)} if known else {"way": "there", "there": ""}
        if not there:
            return {"way": "no relative", "there": role}
        ways = {person.id: self._fits_relative(keys, named, person) for person in self._people(*there)}
        way = min(filter(None, ways.values()), key=_RANK.__getitem__, default="")
        if not way:
            return {"way": "another partner" if role == "husband or wife" else "contradicts", "there": self.facts.show(*there)}
        return {"way": way, "there": self.facts.show(*(pid for pid, one in ways.items() if one == way))}

    def _name(self, record: str, text: str) -> dict[str, Any]:
        """The name itself. Here every word and every letter counts: a tree that says Salhadas does not have Talhadas."""
        last, comma, first = text.partition(",")  # Papoila, Rosa
        keys = [key for one in (text, f"{first} {last}" if comma else "") for key in _names_in(one)[:1] if _said(key)]
        if not keys:
            return _cannot(f"Write the whole name into the column \"{NEEDED['value']}\".")
        person, ways = self.tree.people[record], []
        theirs = [gm.name_key(raw).words for raw in person.names]
        for key in keys:
            way = _fits(key, person) or "contradicts"
            if way == "there" and not any(set(_said(key)) <= set(words) for words in theirs):
                way = "other spelling" if any(all(ai.surnames_meet((word,), words) for word in _said(key)) for words in theirs) else "less exact"
            ways.append(way)
        return {"way": min(ways, key=_RANK.__getitem__), "there": self.facts.show(record)}

    @staticmethod
    def _fits_relative(keys: list[gm.NameKey], named: str, person: gm.Person) -> str:
        """A number alone is enough, and so is a name alone. When the report gives both, both must fit."""
        if not keys:
            return "there" if person.id == named else ""
        way = _fits(keys[0], person)
        if person.id == named:
            return "there" if way in ("other last name", "other first name") else way
        return "another record" if way == "there" and named else way

    def _record_of(self, row: Row, keys: list[gm.NameKey], kinds: Iterable[str]) -> tuple[str, dict[str, Any] | None]:
        """(the record that the line is about, why it cannot be used)"""
        number = _NUMBER.search(row["record"])
        if not number:
            return "", _cannot(NO_RECORD)
        record = f"@{number[1] or number[2]}@"
        people = self._about(record)
        if record in self.tree.families and set(kinds) != {"wedding"}:
            fitting = [pid for pid in people if len(keys) == 1 and _fits(keys[0], self.tree.people[pid])]
            return (fitting[0], None) if len(fitting) == 1 else (record, _cannot(f"{record} is a couple. Write the number of the person."))
        if not people and record not in self.tree.families:
            return record, {"way": "no record", "there": ""}
        fits = [any(_is_meant(key, person) for key in keys) for person in self._people(*people)]
        if keys and people and not (all(fits) if len(keys) > 1 else any(fits)):
            return record, {"way": "other name", "there": self.facts.show(*people)}
        return record, None

    def _out_of_order(self, record: str, kind: str, wanted: gm.DateValue) -> str:
        """A death before the baptism, or a wedding after the burial: then the act is about another person of this name, or a date is wrong."""
        if not wanted.known or wanted.approx:
            return ""
        for person in self._people(*self._about(record)):
            weddings = [family for family in self.facts.marriages[person.id] if not any(pid in self.facts.living for pid in family.spouses)]
            for other in _LIFE:
                for value in _dates(weddings if other == "wedding" else [person], other):
                    first, later = _LIFE.index(other) < _LIFE.index(kind), value.low > wanted.high
                    if value.approx or not (first and later or _LIFE.index(other) > _LIFE.index(kind) and value.high < wanted.low):
                        continue
                    again = " Parents often gave the name of a dead child again, so look for two children of this name." if first and kind in ("death", "burial") and other != "wedding" else ""
                    return f"In the tree {self.facts.name(person.id) or person.id} has the {other} {value.raw}, and that is {'after' if later else 'before'} this {kind}. This is another person of the same name, or one of the two dates is wrong.{again}"
        return ""

    def lines(self, row: Row) -> list[dict[str, Any]]:
        """What the tree has for one line of a report. "Death and burial" and "parents" are two facts, and each is told."""
        kinds, roles = _kinds(row["fact"]), _roles(row["fact"])
        wanted, unsure, problem = _wanted(row["value"], "wedding" in kinds)
        new, a_name = bool(_NEW.match(row["record"])), None
        keys = _names_in(row["name"], couple="wedding" in kinds)
        record, refused = ("", None) if new else self._record_of(row, keys, kinds)
        parts = _parts(_ASIDE.sub("", row["value"])) if len(roles) > 1 else [_ASIDE.sub("", row["value"])]
        if row.fault:
            found = {row["fact"]: _cannot(row.fault)}
        elif kinds and (roles or _OTHER_PERSON.search(row["fact"])):
            found = {row["fact"]: _cannot("The column Fact names another person. Give that person a line of his or her own, with his or her number. Here write only the word for the fact.")}
        elif not kinds and not roles and not (a_name := _NAME.fullmatch(row["fact"])):
            found = {row["fact"]: {"way": "not compared", "there": ""}}
        elif kinds and problem:
            found = {row["fact"]: problem}
        elif roles and len(parts) != len(roles):
            found = {row["fact"]: _cannot("Write both parents with \"and\" between them, or one line for each.")}
        elif refused:
            found = {row["fact"]: refused}
        elif a_name:
            found = {row["fact"]: {"way": "not found", "there": ""} if new else self._name(record, row["value"])}
        elif roles:
            found = {role: {"way": "not found", "there": ""} if new else self._relative(record, role, part) for role, part in zip(roles, parts)}
        else:
            found = {kind: self._new(row["name"], kind, wanted, unsure) if new else self._event(record, keys, kind, wanted, unsure) for kind in kinds}
        known = bool(self._about(record)) and refused is None
        hidden = self._may_be_living(record, known, kinds, roles, wanted, self._dated_long_ago(row, keys)) or known and not a_name and self._young_stranger(record, keys, kinds, roles, wanted)
        for kind, one in found.items():
            if kind in _LIFE and one["way"] not in ("there", "unreadable") and not hidden and not new and not refused:
                one["against"] = self._out_of_order(record, kind, wanted)
        if new and row.state == "enter" and (alone := next((one for one in found.values() if one["way"] in ("not found", "no day")), None)) and self._alone(row, keys):
            alone["also"] = COUPLE_ALONE if "wedding" in kinds else ALONE
        who = record or " ".join(word for key in keys for word in key.words)
        said = {**dict.fromkeys(kinds, (wanted.low, wanted.high)), **{role: gm.name_key(_NUMBER.sub(" ", part)).first for role, part in zip(roles, parts)}}
        return [self._result(row, record or ("new" if new else ""), fact if len(found) > 1 else row["fact"], one, hidden) | {"same": (who, fact, said.get(fact, row["value"]))}
                for fact, one in found.items()]

    def _alone(self, row: Row, keys: list[gm.NameKey]) -> bool:
        """Does no line of this report say whose child, husband or wife this new person is? True only once for each person."""
        people = {(row.report, self._plain(key)) for key in keys}
        if not people or people & self._related or _NUMBER.search(row["record"] + " " + row["name"]):
            return False
        self._related |= people
        return True

    def _result(self, row: Row, record: str, fact: str, one: dict[str, Any], hidden: bool) -> dict[str, Any]:
        people = self._people(*self._about(record))
        named = (_couple_fits(keys, people) or "other name") if (keys := _names_in(row["name"], couple=len(people) == 2)) and people else ""
        if one["way"] == "there" and named == "no name":
            one = {"way": named, "there": self.facts.show(*(person.id for person in people if _nameless(person)))}
        there = HIDDEN if hidden and one.get("a_date") else one["there"]
        out = {
            "report": row.report, "line": row.line, "record": record, "who": self._who(row, record, named), "name_in_the_tree": named, "fact": fact, "value": row["value"], "source": row["source"],
            "state": row["state"], "means": row.state, "way": one["way"], "says": " ".join(filter(None, (WAYS[one["way"]].format(there=there), one.get("against"), one.get("also")))),
            "found": one.get("found", ""), "its_year": one.get("its_year", False), "fits_the_life": not one.get("against"),
        }
        # This cell can say more than the kind of fact: "wife Lia Ventoinha".
        plain = {"fact": tr.listed([*_kinds(row["fact"]), *_roles(row["fact"])]) or ("name" if _NAME.fullmatch(row["fact"]) else "another fact")} if fact == row["fact"] else {}
        if not hidden:
            kept = [name for name in ("who", "fact", "value", "source", "state") if self.facts.living_names.people(row["name"] if name == "who" else out[name])]
            if "who" in kept:
                out["who"] = self.facts.show(*(person.id for person in people)) if people else record or "A person"
            if "value" in kept and one["way"] == "unreadable":
                out["says"] = f"This line cannot be compared. {one['plain']}"
            return out | {name: plain.get(name, "") for name in kept if name != "who"} | ({"says": f"{out['says']} {KEPT_BACK}".strip()} if kept else {})
        # Lists get shared. So the number has to do, and what the report says about this person stays in the report.
        unread = {"says": f"This line cannot be compared. {one['plain']}"} if one["way"] == "unreadable" else {}
        return out | plain | {"who": f"{record or 'A person'} (possibly living)", "value": "", "source": "", "state": row.state} | unread

    def _who(self, row: Row, record: str, named: str) -> str:
        """The person as the report writes it, and the name in the tree when no last name is the same."""
        people = self._about(record)
        if not row["name"]:
            return self.facts.show(*people) if people else record
        there = " and ".join(self.facts.name(person.id) or person.id for person in self._people(*people))
        return f"{record} {row['name']}{f' (in the tree {there})' if named in ('other last name', 'other first name') else ''}".strip()

    def _may_be_living(self, record: str, known: bool, kinds: list[str], roles: list[str], wanted: gm.DateValue, dated_long_ago: bool = False) -> bool:
        """Is anybody in this line possibly living: the person, a partner, a relative in the tree, or one whom the tree does not know?

        `known`: the tree has this record, and the name fits. For anybody else only an old date shows that the person is dead, in this line or in another one.
        """
        people = self._about(record)
        partners = self._relatives(record, "husband or wife") if "wedding" in kinds and record in self.tree.people else []
        if any(pid in self.facts.living for pid in people + partners):
            return True
        if not known:
            return not self._long_ago(wanted, kinds) and not dated_long_ago
        return any(pid in self.facts.living for role in roles for pid in self._relatives(record, role))

    def _young_stranger(self, record: str, keys: list[gm.NameKey], kinds: list[str], roles: list[str], wanted: gm.DateValue) -> bool:
        """Does this line name somebody whom the tree does not have for this person, and who may have been born less than 110 years ago?

        A father, a husband, or the other one of a wedding. A word that nobody compares, such as child or godfather, can name somebody too.
        """
        if record not in self.tree.people or kinds and "wedding" not in kinds:
            return False
        if kinds:
            couple = self._people(record, *self._relatives(record, "husband or wife"))
            unknown = [] if len(keys) < 2 or self._long_ago(wanted, kinds) or all(any(_is_meant(key, person) for person in couple) for key in keys) else ["husband or wife"]
        else:
            unknown = [role for role in roles if not self._relatives(record, role)] if roles else ["child"]
        return any(self.facts.unknown_may_be_living(record, role) for role in unknown)


# --------------------------------------------------------------------------------------
# The answer
# --------------------------------------------------------------------------------------

# The lists of an answer: title, something to look at, the state is shown. Every fact is in one of them, or it is in the tree.
LISTS = {
    "does_not_fit": ("These do not fit the life of the person in the tree. Do not enter them before you know whose act it is:", True, False),
    "not_entered": ("Enter these, or say why not:", True, False),
    "disputed": ("Your reports disagree about these. Read both lines, settle it, and correct the older one:", True, True),
    "unclear": ("The column State must begin with enter, wait or rejected. These lines say something else:", True, True),
    "unreadable": ("Nobody can compare these lines. Correct them:", True, False),
    "rejected_but_there": ("Rejected in the report, but in the tree. Look at each one: take it out of the tree, or correct the report:", True, False),
    "entered_too_early": ("The report says that they wait, but the tree has them already:", True, True),
    "waiting": ("Waiting:", False, True),
    "rejected": ("", False, False),
    "not_compared": ("Not compared. Look these up yourself, and write \"entered\" into the column State of those that are in the tree:", True, False),
    "said_to_be_entered": ("Not compared, but the report says that they are entered:", False, False),
}
_CLAIMED = re.compile(r"\W*(?:entered|done|in the tree)\b", re.IGNORECASE)


def _list_of(one: dict[str, Any]) -> str:
    """The list for one fact, or "" when it is in the tree."""
    way, there = one["way"], one["way"] in ("there", "found")
    if one["others"] and way != "unreadable":
        if there and one["means"] == "wait" and one["others"] == {"enter"}:
            return ""  # the other report has settled it
        if one["others"] | {one["means"]} >= {"enter", "rejected"} or {"enter", "wait"} == one["others"] | {one["means"]} and not there:
            return "disputed"
    if one["means"] == "enter":
        return "" if there else "unreadable" if way == "unreadable" else "does_not_fit" if not one["fits_the_life"] else "not_entered" if way != "not compared" else "said_to_be_entered" if _CLAIMED.match(one["state"]) else "not_compared"
    if one["means"] == "wait":
        return "entered_too_early" if there else "waiting"
    if one["means"] == "rejected":
        return "unreadable" if way == "unreadable" else "rejected_but_there" if there or one["its_year"] else "rejected"
    return "unclear"


def compare(rows: Iterable[Row], tree: gm.Tree) -> dict[str, Any]:
    comparison, rows = Comparison(tree), list(rows)
    comparison.learn(rows)
    found = [one for row in rows for one in comparison.lines(row)]
    means: dict[Any, set[str]] = {}
    for one in found:
        means.setdefault(one["same"], set()).add(one["means"])
    # What other lines say about the very same fact: one report proposes it, and a later one rejects it.
    for one in found:
        one["others"] = means[one.pop("same")] - {one["means"]}
    lists: dict[str, list[dict[str, Any]]] = {name: [] for name in LISTS}
    there = []
    for one in found:
        (lists[name] if (name := _list_of(one)) else there).append(one)
    for one in found:
        del one["others"]
    hidden = any("(possibly living)" in one["who"] for name, (title, _, _) in LISTS.items() if title for one in lists[name])
    known = [{key: one[key] for key in ("report", "line", "fact")} for one in there if not one["found"]]
    return {"facts": len(found), "in_the_tree": len(there), "lines_in_the_tree": known, "new_and_in_the_tree": [one for one in there if one["found"]], **lists, "why_hidden": WHY_HIDDEN if hidden else ""}


THE_TEXT = "The report"


def about(reports: Iterable[Path], people: Iterable[str]) -> list[Row]:
    """The lines about these people: by number, or by name when one side has no number. A search should begin with them."""
    wanted = [(f"@{found[1] or found[2]}@" if (found := _NUMBER.search(one)) else "", _names_in(_NUMBER.sub(" ", one))) for one in people]
    out = []
    for row in read_reports(reports).rows:
        number = None if _NEW.match(row["record"]) else _NUMBER.search(row["record"])
        record, keys = f"@{number[1] or number[2]}@" if number else "", _names_in(row["name"])
        if any(pid == record if pid and record else _one_name(names, keys) for pid, names in wanted):
            out.append(row)
    return out


def pointer(row: Row, folder: Path) -> str:
    """Where a line stands, what kind of fact it is, and its state. No name and no date, because the person may be living."""
    facts = [*_kinds(row["fact"]), *_roles(row["fact"])]
    other = "name" if _NAME.fullmatch(row["fact"]) else "another fact"
    return f"{Path(row.report).relative_to(folder)}, line {row.line}: {' and '.join(facts) or other} ({row.state})"


def _one_name(names: list[gm.NameKey], keys: list[gm.NameKey]) -> bool:
    """First name and one last name in common. A first name alone is nobody."""
    return any(a.rest and b.rest and am.same_first(a.first, b.first) and ai.surnames_meet(a.rest, b.rest) for a in names for b in keys)


def run(tree: gm.Tree, reports: Iterable[Path], text: str = "") -> dict[str, Any]:
    """Compare the tables of these reports, or of one report given as text, with the tree."""
    if not tree.people:
        raise ValueError(f"{NOTHING} No people were found in the tree. Is this a GEDCOM file?")
    paths = list(reports)
    read = read_reports(paths)
    if text.strip():
        found = rows_of(text, THE_TEXT)
        (read.without if found is None else read.with_table).insert(0, THE_TEXT)
        read.rows = (found or []) + read.rows
    if not read.with_table:
        if read.broken:
            raise ValueError(f"{NOTHING} {next(iter(read.broken.values()))}")
        where = f"No report in {', '.join(map(str, paths))} has a" if len(read.without) != 1 else f"{read.without[0]} has no"
        only = "" if len(read.without) != 1 else text if text.strip() else hio.read_text_verified(Path(read.without[0]))
        raise ValueError(f"{NOTHING} {where} table with the columns Record, Fact and {NEEDED['value']}.{_missing_column(only)} Free text cannot be compared. "
                         f"Write one line for each fact below this head (`archivist not-entered --table` prints it): {TABLE.splitlines()[-2]}")
    filled = {row.report for row in read.rows}
    return {"reports": len(read.with_table), "without_table": read.without, "empty_table": [name for name in read.with_table if name not in filled],
            "broken_reports": [*read.broken.values()], **compare(read.rows, tree)}


def in_words(one: dict[str, Any]) -> str:
    return f"{one['who']}, {one['fact']} {one['value']}".strip()


def _claimed(one: dict[str, Any]) -> str:
    """The report says that the work is done, and the tree says that it isn't."""
    return f" The report says \"{one['state']}\"." if _CLAIMED.match(one["state"]) else ""


def _named(paths: Iterable[str]) -> dict[str, str]:
    """A short name for each report. Many reports are called Findings.md, so then the folder stands before it."""
    paths = [*dict.fromkeys(paths)]
    often = Counter(Path(path).name for path in paths)
    return {path: Path(path).name if often[Path(path).name] == 1 else str(Path(*Path(path).parts[-2:])) for path in paths}


def _some(names: list[str]) -> str:
    return f"{', '.join(names[:10])}{', ...' if len(names) > 10 else ''}"


def format_result(report: dict[str, Any]) -> str:
    number = {name: len(report[name]) for name in LISTS}
    counted = {"Facts": report["facts"], "In the tree": report["in_the_tree"], "Not in the tree, or different there": number["does_not_fit"] + number["not_entered"],
               "Waiting": number["waiting"] + number["entered_too_early"], "Rejected": number["rejected"] + number["rejected_but_there"]}
    # These are rare, so they are named only when there are some.
    rare = {"Disputed": number["disputed"], "Cannot be read": number["unreadable"] + number["unclear"], "Not compared": number["not_compared"] + number["said_to_be_entered"]}
    lines = [" ".join([f"Reports with the table \"Facts for the tree\": {report['reports']}.", *(f"{what}: {many}." for what, many in (counted | {w: m for w, m in rare.items() if m}).items())])]
    named = _named([*report["without_table"], *report["empty_table"], *(one["report"] for name in (*LISTS, "lines_in_the_tree", "new_and_in_the_tree") for one in report[name])])
    for name, (title, _, with_state) in LISTS.items():
        if title and report[name]:
            lines += ["", title, *(f"- {named[one['report']]}, line {one['line']}: {in_words(one)}. {one['says']}".rstrip()
                                   + (f" (State: {one['state']})" if with_state else _claimed(one)) for one in report[name])]
    if report["rejected"]:
        lines += ["", f"Rejected in the report, and not in the tree either: {hio.count(number['rejected'], 'fact')}. Nothing to do."]
    if report["lines_in_the_tree"]:
        known = [f"{named[one['report']]} line {one['line']} ({one['fact']})" for one in report["lines_in_the_tree"]]
        lines += ["", f"In the tree already: {_some(known)}"]
    if report["new_and_in_the_tree"]:
        lines += ["", "Called new in the report, but the tree has this name on this day. Is it the same person? Then write the number into the report:",
                  *(f"- {named[one['report']]}, line {one['line']}: {in_words(one)} is {one['found']}." for one in report["new_and_in_the_tree"])]
    lines += [""] * bool(report["broken_reports"]) + report["broken_reports"]
    if report["empty_table"]:
        lines += ["", f"The table is empty: {_some([named[path] for path in report['empty_table']])}. Did this report find nothing for the tree?"]
    if report["without_table"]:
        lines += ["", f"No such table, so nothing was compared: {hio.count(len(report['without_table']), 'report')}. {_some([named[path] for path in report['without_table']])}"]
    return "\n".join([*lines, *(["", report["why_hidden"]] if report.get("why_hidden") else []), "", "This compares dates and names. It does not say whether a fact is right."])


def to_look_at(report: dict[str, Any]) -> bool:
    """Is there anything to do? A report that nobody can read is no good answer either."""
    return bool(report["broken_reports"] or any(report[name] for name, (_, look, _) in LISTS.items() if look))


@hio.refusals_as_text
def main(argv: list[str] | None = None) -> int:
    vault, rest = hio.extract_vault_arg(argv)
    p = hio.Parser(prog="archivist not-entered", description="Which facts of your reports are not in the tree yet? Reads the table \"Facts for the tree\" at the end of each report. Add --vault FOLDER when the vault is not ./vault.",
                   formatter_class=argparse.RawDescriptionHelpFormatter, epilog=f"The table for the end of a report:\n\n{TABLE}")
    p.add_argument("reports", nargs="*", type=Path, metavar="REPORT", help="Reports, or folders with reports. Without one: the folder stage_a of the vault.")
    p.add_argument("--gedcom", type=Path, metavar="TREE", help="The tree as it is now, as a GEDCOM file.")
    p.add_argument("--table", action="store_true", help="Print the empty table for a report, and stop.")
    p.add_argument("--json", action="store_true", help="Print JSON.")
    args = p.parse_args(rest)
    if args.table:
        print(TABLE, end="")
        return 0
    if args.gedcom is None:
        raise ValueError(f"{NOTHING} Name the tree: archivist not-entered --gedcom TREE")
    report = run(gm.load_tree(args.gedcom), args.reports or [hio.require_vault(Path(vault)) / "stage_a"])
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else format_result(report))
    return 1 if to_look_at(report) else 0


if __name__ == "__main__":
    raise SystemExit(main())
