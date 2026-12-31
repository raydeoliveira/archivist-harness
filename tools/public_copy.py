#!/usr/bin/env python3
"""Compares a public copy with the private tree it was made from: who is the same person, and who has lost parents or partners on the way.

A program that leaves out everybody without a date also leaves out the parents whom a wedding act names. Every total looks right afterwards.
`archivist before publish --made-from` uses it. Pure Python 3 standard library only. Zero network calls.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import sys
from typing import Iterable

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import gedcom_model as gm  # noqa: E402
import tree_rules as tr  # noqa: E402


def same_people(private: gm.Tree, copy: gm.Tree) -> dict[str, list[str]]:
    """Private ID -> the cards in the copy that can be this person: one name, and one ID or the most dated facts in common. A copy often has other record numbers."""
    by_fact: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for person in copy.people.values():
        for fact in _dated(person):
            by_fact[fact].append(person.id)
    out = {}
    for pid, person in private.people.items():
        other = copy.people.get(pid)
        if other is not None and other.key.full == person.key.full:
            out[pid] = [pid]
        elif shared := Counter(xref for fact in _dated(person) for xref in by_fact.get(fact, ())):
            out[pid] = [xref for xref, number in shared.items() if number == max(shared.values())]
    return out


def _dated(person: gm.Person) -> set[tuple[str, str, str]]:
    return {(event.tag, " ".join(event.date.raw.upper().split()), person.key.full) for event in person.events if event.date and event.date.known}


def relatives_left_out(private: tr.Facts, copy: tr.Facts) -> dict[str, dict[str, list[str]]]:
    """"parents" and "partners" -> {ID in the copy: names in the private tree} for people who have such relatives there and none at all in the copy.

    Relatives who may be living do not count, because they have to be missing. Those without a name do not count either.
    """
    lost: dict[str, dict[str, list[str]]] = {"parents": {}, "partners": {}}
    for pid, others in same_people(private.tree, copy.tree).items():
        if pid in private.living or any(other in copy.living for other in others):
            continue
        for kind, there, here in (("parents", private.homes, copy.homes), ("partners", private.marriages, copy.marriages)):
            names = [private.tree.people[p].name for p in _couple(private, there[pid], pid) if p not in private.living and private.tree.people[p].key.full]
            if names and not any(_couple(copy, here[other], other) for other in others):
                lost[kind][others[0]] = names
    return lost


def _couple(facts: tr.Facts, families: Iterable[gm.Family], but: str) -> list[str]:
    return list(dict.fromkeys(p for family in families for p in family.spouses if p != but and p in facts.tree.people))
