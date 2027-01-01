#!/usr/bin/env python3
"""Which acts name the parents of somebody? `archivist before search --gedcom TREE --person @I12@` prints them.

The baptism is only one of them. A wedding usually names the parents of both. When a widow or widower marries again, the act names the
dead husband or wife, sometimes with the parents. The acts of brothers and sisters name the same parents.
People who may be living appear with their ID only, and nothing is told about their families.
Pure Python 3 standard library only. Zero network calls. Changes nothing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
import re
import sys

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import acts_index as ai  # noqa: E402
import gedcom_model as gm  # noqa: E402
import tree_rules as tr  # noqa: E402

SHOWN = 6
_ID = re.compile(r"@[^@\s]+@|\b[A-Z]{1,3}\d+\b")
_WIDOWED = {"M": "The act of a widower names the dead wife, sometimes with her parents.", "F": "The act of a widow names the dead husband, sometimes with his parents."}


@dataclass
class Asked:
    """The people of a search: record IDs have become names, and the notes say which acts may name their parents."""

    names: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    problem: str = ""
    instead: list[str] = field(default_factory=list)  # the people to ask for after a problem


def look_up(gedcom: str, people: list[str], years: tuple[int, int], with_tree: str) -> Asked:
    """Find the people of a search in the tree. `with_tree` is the same command with a tree, for a record ID that came without one."""
    if not gedcom:
        numbers = ", ".join(person for person in people if _ID.fullmatch(person.strip()))
        return Asked(people, [f"{numbers} is only a number, and the lists of acts and of empty searches go by names. With the tree, the gate finds the name: {with_tree}"] if numbers else [])
    tree = gm.load_tree(Path(gedcom))
    facts, out = tr.Facts(tree, gm.day_of(date.today())), Asked()
    for person in people:
        pid, name = _parts(person)
        if problem := _wrong_id(facts, pid, name):
            return Asked(people, problem=problem, instead=[(name or "NAME") if one == person else one for one in people])
        if not pid:
            out.names.append(person)
            out.notes.append(_who_is(facts, name, years))
        elif pid in facts.living:
            out.names.append(pid)
            out.notes.append(f"By the dates in the tree {pid} may be living, so the name and the family stay out of this answer. Died long ago? Then the tree needs a date for this person or for a relative.")
        else:
            out.names.append(person if name else f"{facts.name(pid)} {pid}".strip())
            out.notes += naming_the_parents(facts, pid)
    return out


def _parts(person: str) -> tuple[str, str]:
    """("@I12@", "Rosa Papoila") from "Rosa Papoila @I12@". One of them may be empty."""
    found = _ID.search(person)
    return (f"@{found[0].strip('@')}@", " ".join(_ID.sub(" ", person).split())) if found else ("", person)


def _wrong_id(facts: tr.Facts, pid: str, name: str) -> str:
    """The number is not in the tree, or it belongs to somebody with another first name."""
    if not pid or pid in facts.living:
        return ""
    if not (known := facts.tree.people.get(pid)):
        return f"Not in this tree: {pid}. Is it the number from another tree? Ask for the name, and the gate gives the IDs."
    if name and all(gm.same_first_name(gm.name_key(name), gm.name_key(raw)) is False for raw in known.names):
        return f"In this tree {pid} is {facts.name(pid) or 'somebody else'}, and you wrote {name}. One of the two is wrong, and a search for the wrong person is lost. Ask for the name, and the gate gives the IDs."
    return ""


def _who_is(facts: tr.Facts, name: str, years: tuple[int, int]) -> str:
    """A name was given. Which records can it be? Those near the years come first. People who may be living are never mentioned."""
    key = gm.name_key(name)
    same = [
        person.id for person in facts.tree.people.values() if person.id not in facts.living
        and any(gm.same_first_name(key, other) and (not key.rest or ai.surnames_meet(key.rest, other.rest)) for other in map(gm.name_key, person.names))
    ]
    if not same:
        return f"The tree has nobody called {name}. People who may be living do not count here."
    same.sort(key=lambda pid: _distance(facts, pid, years))
    return f"In the tree {name} can be: {_list(facts, same)}. Give the right ID as --person, and the gate also names the relatives whose acts may name the parents."


def _distance(facts: tr.Facts, pid: str, years: tuple[int, int]) -> int:
    """Days from the birth to the years of the search. Somebody without a date comes last."""
    when = facts.born(pid) or facts.died(pid)
    if not when:
        return gm.day_number(9999, 1, 1)
    return abs((when.low if when.low > gm.OPEN_LOW else when.high) - gm.day_number(years[0], 1, 1))


def _list(facts: tr.Facts, ids: list[str]) -> str:
    """People with their dates, the first few of them."""
    shown = []
    for pid in ids[:SHOWN]:
        when = facts.born(pid) or facts.died(pid)
        weddings = [f"married {family.date('MARR').raw}" for family in facts.marriages[pid] if family.date("MARR") and not any(one in facts.living for one in family.spouses)]
        shown.append(", ".join([facts.show(pid), *([] if pid in facts.living else [*([when.text] if when else []), *weddings])]))
    return "; ".join(shown) + (f"; and {len(ids) - SHOWN} more" if len(ids) > SHOWN else "")


# --------------------------------------------------------------------------------------
# Acts that name the parents
# --------------------------------------------------------------------------------------

def naming_the_parents(facts: tr.Facts, pid: str) -> list[str]:
    """Other acts that may name a missing father or mother. Nothing when the tree has both."""
    parents = {role: parent for family in facts.homes[pid] for parent, role in _parents(facts, family)}
    if len(parents) > 1:
        return []
    missing = "parents" if not parents else "mother" if "father" in parents else "father"
    out = [*_own_weddings(facts, pid), *_later_weddings(facts, pid), *_brothers_and_sisters(facts, pid)]
    for role, parent in parents.items():
        dead = "wife" if missing == "mother" else "husband"
        out += [f"The {role}, {facts.show(parent)}, married {shown}. Is this the {missing}? If not, the act of a later wedding names the dead {dead}."
                for family, shown in _weddings(facts, parent) if family not in facts.homes[pid]]
    return [f"The tree has no {missing} of {facts.show(pid)}. The baptism is not the only act that names {'them' if missing == 'parents' else 'the ' + missing}. Look for these too:", *out]


def _parents(facts: tr.Facts, family: gm.Family) -> list[tuple[str, str]]:
    """Father and mother of a family. A record without a name, or called "Unknown", is nobody."""
    keys = {parent: facts.tree.people[parent].key for parent, _ in facts.tree.parents_in(family)}
    return [(parent, role) for parent, role in facts.tree.parents_in(family) if any(keys[parent].words) and not keys[parent].nobody]


def _weddings(facts: tr.Facts, pid: str, without: str = "") -> list[tuple[gm.Family, str]]:
    """(family, "husband or wife with date") for the weddings of a person, except those with one partner. The first wedding comes first."""
    out = []
    for family in sorted(facts.marriages[pid], key=lambda one: one.date("MARR").high if one.date("MARR") else gm.OPEN_HIGH):
        partners = [other for other in family.spouses if other != pid and other in facts.tree.people]
        if without not in partners and (partners or family.date("MARR")):
            out.append((family, f"{facts.show(*partners) or 'somebody without a name'} ({family.id}, {facts.wedding(family)})"))
    return out


def _own_weddings(facts: tr.Facts, pid: str) -> list[str]:
    own = [f"Wedding of {facts.show(pid)} with {shown}. A wedding usually names the parents of both." for _, shown in _weddings(facts, pid)]
    return own or [f"A wedding of {facts.show(pid)}, which the tree does not have. If there was one, the act usually names the parents of both."]


def _later_weddings(facts: tr.Facts, pid: str) -> list[str]:
    """The husband or wife married again. An earlier wedding of the partner does not help."""
    out = []
    for family in facts.marriages[pid]:
        for partner in (one for one in family.spouses if one != pid and one in facts.tree.people):
            for other, shown in _weddings(facts, partner, without=pid):
                later = _is_later(facts, pid, family, other)
                if later is not False:
                    begin = f"{facts.show(partner)} married again, with {shown}." if later else f"{facts.show(partner)} also married {shown}. Was that later?"
                    out.append(f"{begin} {_WIDOWED.get(facts.tree.people[partner].sex, 'The act of a second wedding names the dead husband or wife, sometimes with the parents.')}")
    return out


def _is_later(facts: tr.Facts, pid: str, first: gm.Family, second: gm.Family) -> bool | None:
    """Did the second wedding come after the first one, or after the death of the person? None when the dates do not say it."""
    day, wedding, death = second.date("MARR"), first.date("MARR"), facts.died(pid)
    if not (day and day.known):
        return None
    if wedding and wedding.known and day.high < wedding.low:
        return False
    if death and day.low >= death.high or wedding and wedding.known and day.low > wedding.high:
        return True
    return None


def _brothers_and_sisters(facts: tr.Facts, pid: str) -> list[str]:
    """Other children of the same family. When only one parent is known, also that parent's children without a second one."""
    homes = {family.id: family for family in facts.homes[pid]}
    for family in facts.homes[pid]:
        for parent, _ in _parents(facts, family):
            homes |= {other.id: other for other in facts.marriages[parent] if len(_parents(facts, other)) == 1}
    found = [child for family in homes.values() for child in facts.tree.natural_children(family) if child != pid]
    return [f"Brothers and sisters: {_list(facts, list(dict.fromkeys(found)))}. Their baptisms and weddings may name the same parents."] if found else []
